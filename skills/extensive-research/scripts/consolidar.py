#!/usr/bin/env python3
"""
Consolidates raw data from a round, measures novelty, and applies verdicts.

Two subcommands, both operating on the theme directory (<dir>):

  python3 consolidar.py juntar --dir <dir> --rodada N --modo relatorio|censo [--lote 8]
      Reads <dir>/brutos/r<N>-*.json, deduplicates against candidatos.json
      (including previous rounds), assigns stable IDs to new items, updates
      estado.json (previously seen URLs/keys and round novelty), and prints
      a short JSON to stdout: {total, novos, novidade, lotes: [[ids], ...]}.
      Only new or modified items in this round are included in verification
      batches.
      --ja-vistos <arquivo> [--ja-vistos-modo marcar|excluir]: items matching
      the already-seen list are marked with ja_visto; in "excluir" mode,
      they are excluded from verification and from the final output.

  python3 consolidar.py aplicar --dir <dir> --modo relatorio|censo
      Reads <dir>/verificacao/*.json and records the verdict for each candidate.
      Writes claims.json (report mode) or linhas.json (census mode) with items
      that have not been refuted (refuted items go to descartados.json) and
      prints a summary.

Novelty: in report mode, the fraction of source URLs in this round that have
never been seen before; in census mode, the fraction of entity keys in this
round that have never been seen before.
"""
import argparse
import glob
import json
import os
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit


def norm(texto):
    # Entity identifiers may contain meaningful punctuation (C, C++, C#).
    text = " ".join(unicodedata.normalize("NFC", texto or "").casefold().split())
    return re.sub(r"\s*\|\s*", "|", text)


def norm_url(url):
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw if "://" in raw else "//" + raw)
    except ValueError:
        return raw
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.startswith("utm_") and k not in {"fbclid", "gclid"}]
    if host == "youtube.com" and parts.path == "/watch":
        query = [(k, v) for k, v in query if k == "v"]
    return host + parts.path.rstrip("/") + ("?" + urlencode(query) if query else "")


def tokens(texto):
    return {w for w in norm(texto).split() if len(w) > 3}


def ler(caminho, padrao):
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    return padrao


def gravar(caminho, obj):
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def chave(item, modo):
    if modo == "censo":
        return norm(item.get("chave") or item.get("nome"))
    # Preserve operators, number signs and significant case in evidence claims.
    return " ".join(unicodedata.normalize("NFC", item.get("afirmacao") or "").split())


def mesclar_fontes(destino, novas):
    vistas = {norm_url(f.get("url")) for f in destino}
    for f in novas or []:
        if norm_url(f.get("url")) not in vistas:
            destino.append(f)
            vistas.add(norm_url(f.get("url")))


def agrupar_em_lotes(itens, tamanho):
    """Group likely duplicate items (shared source or similar text) into the same batch,
    so the verifier can mark them with `duplicata_de`. Semantic deduplication is
    handled by the verifier; this step only determines which items are grouped
    together."""
    pai = list(range(len(itens)))

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    for i in range(len(itens)):
        for j in range(i + 1, len(itens)):
            if parecidos(itens[i], itens[j]):
                pai[raiz(j)] = raiz(i)
    grupos = {}
    for i in range(len(itens)):
        grupos.setdefault(raiz(i), []).append(itens[i]["id"])
    lotes, atual = [], []
    for g in sorted(grupos.values(), key=len, reverse=True):
        while len(g) > tamanho:  # group larger than the batch size: split into chunks
            lotes.append(g[:tamanho])
            g = g[tamanho:]
        if len(atual) + len(g) > tamanho:
            lotes.append(atual)
            atual = []
        atual += g
    if atual:
        lotes.append(atual)
    return lotes


def parecidos(a, b):
    """Same neighborhood: shared source or token Jaccard similarity >= 0.3."""
    ua = {norm_url(f.get("url")) for f in a.get("fontes", []) if f.get("url")}
    ub = {norm_url(f.get("url")) for f in b.get("fontes", []) if f.get("url")}
    ta, tb = tokens(a.get("afirmacao") or a.get("nome")), tokens(b.get("afirmacao") or b.get("nome"))
    return bool(ua & ub) or (bool(ta | tb) and len(ta & tb) / len(ta | tb) >= 0.3)


def ler_ja_vistos(caminho):
    """List of previously seen items: one token per line (URL, numeric ID, or entity key/name).

    Optional sections (`## URLS`, `## IDS`, `## CHAVES`) classify the lines. Without
    a header, lines containing a URL scheme or domain are treated as URLs, lines
    containing only digits are treated as IDs, and everything else is treated
    as a key. Under `## CHAVES`, all entries are treated as keys (e.g., `node.js`).
    An ID matches a sequence of 6 or more digits in a source URL path (not in
    the query string).
    """
    urls, ids, pares = set(), set(), set()
    secao = None
    for linha in open(caminho, encoding="utf-8", errors="ignore"):
        t = linha.strip()
        if not t:
            continue
        if t.startswith("## "):
            secao = t[3:].strip().upper()
            continue
        if t.startswith("#"):
            continue
        if secao == "URLS" or (secao is None and (t.startswith("http") or re.match(
                r"^(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/|$)", t, flags=re.I))):
            urls.add(norm_url(t))
        elif secao == "IDS" or (secao is None and t.isdigit()):
            ids.add(t)
        else:
            pares.add(norm(t))  # section == "CHAVES" or free text
    return urls, ids, pares


def bate_ja_visto(item, urls, ids, pares):
    for f in item.get("fontes", []):
        u = f.get("url") or ""
        if norm_url(u) in urls:
            return True
        if ids and any(seg in ids for seg in re.findall(r"(?<![0-9])(\d{6,})(?![0-9])", urlsplit(u).path)):
            return True
    return bool(pares) and norm(item.get("chave") or item.get("nome") or "") in pares


def juntar(a):
    """Idempotent per round: rerunning the same round produces the same result.
    Novelty and batches depend only on previous rounds (estado.vistos_por_rodada)
    and the touched_em field of each candidate."""
    d, N = a.dir, a.rodada
    cand_path = os.path.join(d, "candidatos.json")
    est_path = os.path.join(d, "estado.json")
    candidatos = ler(cand_path, [])
    estado = ler(est_path, {"rodadas": []})
    vpr = estado.setdefault("vistos_por_rodada", {})
    if not vpr and estado.get("urls_vistas"):  # Legacy format: everything belonged to round 1
        vpr["1"] = {"urls": estado["urls_vistas"], "chaves": estado.get("chaves_vistas", [])}
    for c in candidatos:  # Legacy format: missing the tocado_em field
        c.setdefault("tocado_em", [c.get("rodada", 1)])
    urls_antes = set()
    for r, v in vpr.items():
        if int(r) < N:
            urls_antes |= set(v.get("urls", []))

    for c in candidatos:
        c["_chave"] = chave(c, a.modo)
    por_chave = {c["_chave"]: c for c in candidatos}
    # Legacy round snapshots used punctuation-stripped keys. Prior candidates
    # retain the original names and stable IDs, including ones later rejected.
    chaves_antes = {c["_chave"] for c in candidatos if c.get("rodada", 1) < N}
    prox = max([int(c["id"][1:]) for c in candidatos] or [0]) + 1
    arquivos = sorted(glob.glob(os.path.join(d, "brutos", f"r{N}-*.json")))
    urls_rodada, chaves_rodada, invalidos = set(), set(), []
    for arq in arquivos:
        try:
            bruto = json.load(open(arq, encoding="utf-8"))
        except Exception as e:  # A corrupted file does not abort the round
            invalidos.append(f"{os.path.basename(arq)}: {e}")
            continue
        if not isinstance(bruto, dict) or not isinstance(bruto.get("itens"), list):
            invalidos.append(f"{os.path.basename(arq)}: expected an itens array")
            continue
        for index, item in enumerate(bruto["itens"]):
            expected = "nome" if a.modo == "censo" else "afirmacao"
            if (not isinstance(item, dict) or not isinstance(item.get(expected), str)
                    or not isinstance(item.get("chave", ""), str)
                    or not isinstance(item.get("campos", {}), dict)
                    or not isinstance(item.get("fontes"), list)
                    or not item["fontes"]
                    or not all(isinstance(f, dict) and isinstance(f.get("url"), str)
                               and f["url"].strip() for f in item["fontes"])):
                invalidos.append(f"{os.path.basename(arq)}: invalid item {index}")
                continue
            k = chave(item, a.modo)
            if not k:
                continue
            for f in item.get("fontes", []):
                if f.get("url"):
                    urls_rodada.add(norm_url(f["url"]))
            chaves_rodada.add(k)
            alvo = por_chave.get(k)
            origem = {"familia": bruto.get("familia"), "angulo": bruto.get("angulo"),
                      "arquivo": os.path.basename(arq)}
            if alvo is None:
                fields = ("nome", "chave", "campos", "motivo_inclusao") if a.modo == "censo" else ("afirmacao", "angulo", "confianca")
                novo = {field: item[field] for field in (*fields, "notas") if field in item}
                novo.update({"id": f"c{prox:04d}", "_chave": k, "rodada": N, "tocado_em": [N],
                             "origens": [origem], "fontes": list(item.get("fontes", []))})
                prox += 1
                candidatos.append(novo)
                por_chave[k] = novo
                continue
            n_antes = len(alvo.get("fontes", []))
            mesclar_fontes(alvo.setdefault("fontes", []), item.get("fontes"))
            if origem not in alvo.setdefault("origens", []):
                alvo["origens"].append(origem)
            changed_fields = False
            if a.modo == "censo":
                campos = alvo.setdefault("campos", {})
                for ck, cv in (item.get("campos") or {}).items():
                    if cv not in (None, "", []) and campos.get(ck) in (None, "", []):
                        campos[ck] = cv
                        changed_fields = True
            if (len(alvo["fontes"]) > n_antes or changed_fields) and N not in alvo["tocado_em"]:
                alvo["tocado_em"].append(N)  # New source: verify again in this round

    ja_vistos = 0
    if a.ja_vistos:
        jv = ler_ja_vistos(a.ja_vistos)
        for c in candidatos:
            if N in c["tocado_em"] and bate_ja_visto(c, *jv):
                c["ja_visto"] = a.ja_vistos_modo
                ja_vistos += 1
    tocados = [c for c in candidatos if N in c["tocado_em"] and c.get("ja_visto") != "excluir"]
    # Neighbors from previous rounds: the verifier compares them and marks duplicata_de
    antigos = [c for c in candidatos if N not in c["tocado_em"]]
    for c in tocados:
        viz = [o["id"] for o in antigos if parecidos(c, o)][:5]
        if viz:
            c["vizinhos_anteriores"] = viz
        else:
            c.pop("vizinhos_anteriores", None)

    if a.modo == "relatorio":
        novidade = len(urls_rodada - urls_antes) / len(urls_rodada) if urls_rodada else 0.0
    else:
        novidade = len(chaves_rodada - chaves_antes) / len(chaves_rodada) if chaves_rodada else 0.0
    vpr[str(N)] = {"urls": sorted(urls_rodada), "chaves": sorted(chaves_rodada)}
    estado.pop("urls_vistas", None)
    estado.pop("chaves_vistas", None)
    estado["rodadas"] = [r for r in estado["rodadas"] if r.get("rodada") != N]
    estado["rodadas"].append({"rodada": N, "brutos": len(arquivos),
                              "itens_tocados": len(tocados), "novidade": round(novidade, 3)})
    estado["rodadas"].sort(key=lambda r: r["rodada"])
    gravar(cand_path, candidatos)
    gravar(est_path, estado)
    lotes = agrupar_em_lotes(tocados, a.lote)
    gravar(os.path.join(d, f"lotes-r{N}.json"), lotes)
    print(json.dumps({"total": len(candidatos), "tocados": len(tocados), "ja_vistos": ja_vistos,
                      "novidade": round(novidade, 3), "brutos": len(arquivos),
                      "invalidos": invalidos, "lotes": lotes}, ensure_ascii=False))


def csv_text(value):
    # Keep source-derived strings literal in spreadsheets. JSON retains the original.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def escrever_csv(caminho, linhas):
    """Export lines.csv for Excel (UTF-8 with BOM), sorted by score."""
    import csv
    colunas = []
    for c in linhas:
        for k in (c.get("campos") or {}):
            if k not in colunas:
                colunas.append(k)
    with open(caminho, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "nome", "pontuacao", "status", *map(csv_text, colunas), "fonte", "motivo_inclusao", "pontuacao_motivo", "contestada"])
        for c in linhas:
            fontes = c.get("fontes") or []
            prim = next((x for x in fontes if x.get("tipo") == "primaria"), fontes[0] if fontes else {})
            values = [c["id"], c.get("nome"), c.get("pontuacao"), c["veredito"].get("status"),
                        *[(c.get("campos") or {}).get(k, "") for k in colunas],
                        prim.get("url", ""), c.get("motivo_inclusao", ""), c.get("pontuacao_motivo", ""),
                        c["veredito"].get("contestada", "")]
            w.writerow([csv_text(value) for value in values])


def resumir_canais(d, candidatos):
    """Yield by domain (items and status) + channels reported by search engines in the raw data."""
    por_dom = {}
    for c in candidatos:
        fontes = c.get("fontes") or []
        if not fontes:
            continue
        dom = re.sub(r"^https?://(www\.)?", "", (fontes[0].get("url") or "").lower()).split("/")[0]
        r = por_dom.setdefault(dom, {"itens": 0})
        r["itens"] += 1
        st = (c.get("veredito") or {}).get("status", "nao_verificada")
        r[st] = r.get(st, 0) + 1
    declarados = []
    for arq in sorted(glob.glob(os.path.join(d, "brutos", "*.json"))):
        try:
            b = json.load(open(arq, encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(b, dict) or not isinstance(b.get("canais", []), list):
            continue
        for canal in b.get("canais", []):
            if isinstance(canal, dict):
                declarados.append(dict(canal, arquivo=os.path.basename(arq)))
    ordenado = dict(sorted(por_dom.items(), key=lambda kv: -kv[1]["itens"]))
    return {"por_dominio": ordenado, "declarados": declarados}


def aplicar(a):
    d = a.dir
    cand_path = os.path.join(d, "candidatos.json")
    candidatos = ler(cand_path, [])
    for c in candidatos:  # Idempotent: the verdict is always derived from the files
        c.pop("veredito", None)
        c.pop("pontuacao", None)
        c.pop("pontuacao_motivo", None)
    por_id = {c["id"]: c for c in candidatos}
    sem_id, invalidos = [], []

    def ordem_arquivo(caminho):
        # Replay each round in its original order.
        nome = os.path.basename(caminho)
        rod = re.search(r"r(\d+)-", nome)
        return (int(rod.group(1)) if rod else 0, nome.startswith("adv-"), nome)

    ordem = ["confirmada", "plausivel", "refutada"]
    for arq in sorted(glob.glob(os.path.join(d, "verificacao", "*.json")), key=ordem_arquivo):
        nome_arq = os.path.basename(arq)
        try:
            vereditos = ler(arq, {})["vereditos"]
            if not isinstance(vereditos, list):
                raise ValueError("expected a vereditos array")
        except Exception as e:  # Corrupted file: its items are marked as nao_verificada
            invalidos.append(f"{nome_arq}: {e}")
            continue
        round_number, adversarial, _ = ordem_arquivo(arq)
        accepted = ordem if adversarial else [*ordem, "nao_verificada"]
        for v in vereditos:
            if not isinstance(v, dict) or not isinstance(v.get("id"), str) or v.get("status") not in accepted:
                invalidos.append(f"{nome_arq}: invalid verdict")
                continue
            c = por_id.get(v.get("id"))
            if c is None:
                sem_id.append(v.get("id"))
                continue
            if round_number < max(c.get("tocado_em") or [c.get("rodada", 1)]):
                continue  # A later round changed the item; its own verifier must review it.
            if adversarial:
                # Adversarial: only modifies the status (downgrades it) and stores its findings separately;
                # nota, fonte_primaria, and verifier flags remain unchanged.
                ver = c.setdefault("veredito", {"status": "nao_verificada"})
                ver.setdefault("adversarial", []).append(
                    {"status": v.get("status"), "nota": v.get("nota"),
                     "fonte_nao_verificada": v.get("fonte_primaria"), "por": nome_arq})
                novo, atual = v.get("status"), ver.get("status")
                if a.modo == "censo" and novo == "refutada":
                    # Census: when in doubt, keep the row; only the verifier can remove rows.
                    ver["contestada"] = v.get("nota")
                    novo = "plausivel"
                if atual in ordem and novo in ordem and ordem.index(novo) > ordem.index(atual):
                    ver["status"] = novo
                continue
            c["veredito"] = {k: v.get(k) for k in
                             ("status", "nota", "fonte_primaria", "antiga", "fonte_unica_secundaria")}
            c["veredito"]["por"] = nome_arq
            if v["status"] == "nao_verificada":
                continue
            dup = v.get("duplicata_de")
            if isinstance(dup, str) and dup in por_id and dup != c["id"]:
                c["veredito"]["duplicata_de"] = dup
            if isinstance(v.get("campos"), dict):  # Census: verifier corrections
                campos = c.setdefault("campos", {})
                for ck, cv in v["campos"].items():
                    if cv not in (None, "", []):
                        campos[ck] = cv
            if type(v.get("pontuacao")) in (int, float) and 0 <= v["pontuacao"] <= 10:
                c["pontuacao"] = v.get("pontuacao")
                c["pontuacao_motivo"] = v.get("pontuacao_motivo")
    for c in candidatos:
        c.setdefault("veredito", {"status": "nao_verificada"})
        if c.get("ja_visto") == "excluir":
            c["veredito"]["status"] = "ja_visto"
    # Duplicates identified by the verifier: sources and origins are transferred to the canonical item.
    for c in candidatos:
        alvo_id = (c.get("veredito") or {}).get("duplicata_de")
        alvo = por_id.get(alvo_id)
        visitados = {c["id"]}
        while alvo is not None and (alvo.get("veredito") or {}).get("duplicata_de") in por_id \
                and alvo["id"] not in visitados:  # Chain a→b→c, with no cycles
            visitados.add(alvo["id"])
            alvo = por_id[alvo["veredito"]["duplicata_de"]]
        if alvo is None or alvo["id"] in visitados:
            continue
        mesclar_fontes(alvo.setdefault("fontes", []), c.get("fontes"))
        for o in c.get("origens", []):
            if o not in alvo.setdefault("origens", []):
                alvo["origens"].append(o)
        c["veredito"]["status"] = "duplicata"
    gravar(cand_path, candidatos)

    def status(c):
        return (c.get("veredito") or {}).get("status")

    def limpo(c):
        return {k: v for k, v in c.items() if not k.startswith("_")}

    finais = [c for c in candidatos if status(c) not in ("refutada", "duplicata", "ja_visto")]
    if a.modo == "censo":
        finais.sort(key=lambda c: (c.get("pontuacao") is None, -(c.get("pontuacao") or 0)))
    descartados = [c for c in candidatos if status(c) == "refutada"]
    gravar(os.path.join(d, "claims.json" if a.modo == "relatorio" else "linhas.json"),
           [limpo(c) for c in finais])
    gravar(os.path.join(d, "descartados.json"), [limpo(c) for c in descartados])
    if a.modo == "censo":
        escrever_csv(os.path.join(d, "linhas.csv"), finais)
    gravar(os.path.join(d, "canais.json"), resumir_canais(d, candidatos))
    cont = {}
    for c in candidatos:
        s = (c.get("veredito") or {}).get("status", "nao_verificada")
        cont[s] = cont.get(s, 0) + 1
    print(json.dumps({"finais": len(finais), "descartados": len(descartados),
                      "por_status": cont, "vereditos_sem_candidato": sem_id,
                      "invalidos": invalidos}, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("juntar")
    j.add_argument("--dir", required=True)
    j.add_argument("--rodada", type=int, required=True)
    j.add_argument("--modo", choices=["relatorio", "censo"], required=True)
    j.add_argument("--lote", type=int, default=8)
    j.add_argument("--ja-vistos", dest="ja_vistos", help="file of already-seen items, one per line: URL, numeric ID (6+ digits, matched in the URL path) or entity key; optional ## URLS / ## IDS / ## CHAVES sections")
    j.add_argument("--ja-vistos-modo", dest="ja_vistos_modo", choices=["marcar", "excluir"], default="marcar")
    ap = sub.add_parser("aplicar")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--modo", choices=["relatorio", "censo"], required=True)
    a = p.parse_args()
    if a.cmd == "juntar" and (a.lote < 1 or a.rodada < 1):
        p.error("--rodada and --lote must be positive integers")
    if not os.path.isdir(a.dir):
        sys.exit(f"folder does not exist: {a.dir}")
    juntar(a) if a.cmd == "juntar" else aplicar(a)


if __name__ == "__main__":
    main()