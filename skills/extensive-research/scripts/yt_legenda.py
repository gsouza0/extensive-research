#!/usr/bin/env python3
"""Downloads the subtitles of a YouTube video and prints clean text with timestamps.

Usage:
    python3 yt_legenda.py <url-or-id> [--saida file.txt] [--max-chars N]
    python3 yt_legenda.py --buscar "query" [--n 5]

Output (stdout or --saida): header containing title, channel, date, duration,
subtitle language, and chapters, followed by lines in the format "[mm:ss] text",
grouped into blocks of approximately 30 seconds.

Requests ONE language at a time (the video's original language, then en, then pt):
requesting multiple languages at once triggers HTTP 429. If no subtitles are
available, prints only the metadata and the line "SEM_TRANSCRICAO: <reason>";
the caller references the video using its title/description/chapters and marks
the item as having no transcript.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time

YTDLP = os.environ.get("YTDLP", "yt-dlp")


def run(args, timeout=120):
    return subprocess.run([YTDLP, *args], capture_output=True, text=True, timeout=timeout)


def buscar(consulta, n):
    r = run(["--flat-playlist", "--print",
             "%(id)s\t%(title)s\t%(channel)s\t%(duration)s\t%(upload_date)s",
             f"ytsearch{n}:{consulta}"])
    for linha in r.stdout.splitlines():
        partes = linha.split("\t")
        if len(partes) >= 2:
            print(json.dumps({"url": f"https://www.youtube.com/watch?v={partes[0]}",
                              "titulo": partes[1],
                              "canal": partes[2] if len(partes) > 2 else "",
                              "duracao_s": partes[3] if len(partes) > 3 else "",
                              "data": partes[4] if len(partes) > 4 else ""},
                             ensure_ascii=False))
    if r.returncode != 0 and not r.stdout:
        print(f"ERRO_BUSCA: {r.stderr.strip()[-300:]}", file=sys.stderr)
        sys.exit(1)


def ts(seg):
    seg = int(seg)
    h, m, s = seg // 3600, seg % 3600 // 60, seg % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def vtt_para_blocos(caminho, janela=30):
    """Converts VTT (including rolling auto-generated captions) into non-repeating [ts] text blocks."""
    texto = open(caminho, encoding="utf-8").read()
    cues = re.findall(r"(\d+):(\d+):(\d+)\.\d+ --> [^\n]*\n(.*?)(?:\n\n|\Z)", texto, re.S)
    vistos, blocos, atual_ini, atual = set(), [], None, []
    for h, m, s, corpo in cues:
        ini = int(h) * 3600 + int(m) * 60 + int(s)
        for linha in corpo.splitlines():
            limpa = re.sub(r"<[^>]+>", "", linha).strip()
            if not limpa or limpa in vistos:
                continue
            vistos.add(limpa)
            if atual_ini is None:
                atual_ini = ini
            atual.append(limpa)
        if atual_ini is not None and ini - atual_ini >= janela and atual:
            blocos.append(f"[{ts(atual_ini)}] {' '.join(atual)}")
            atual_ini, atual = None, []
    if atual:
        blocos.append(f"[{ts(atual_ini or 0)}] {' '.join(atual)}")
    return blocos


def legenda(url, saida, max_chars, idiomas):
    meta_r = run(["--skip-download", "--dump-json", url])
    if meta_r.returncode != 0:
        message = f"SEM_TRANSCRICAO: metadata failed: {meta_r.stderr.strip()[-300:]}"
        if saida:
            os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
            with open(saida, "w", encoding="utf-8") as output:
                output.write(message + "\n")
        print(message)
        return
    meta = json.loads(meta_r.stdout.splitlines()[-1])
    cab = [f"TITULO: {meta.get('title')}",
           f"CANAL: {meta.get('channel')}",
           f"DATA: {meta.get('upload_date')}",
           f"DURACAO_S: {meta.get('duration')}",
           f"URL: {meta.get('webpage_url', url)}"]
    caps = meta.get("chapters") or []
    if caps:
        cab.append("CAPITULOS: " + " | ".join(f"[{ts(c['start_time'])}] {c['title']}" for c in caps))
    cab.append("DESCRICAO: " + (meta.get("description") or "")[:800].replace("\n", " "))

    original = (meta.get("language") or "").split("-")[0]
    linguas = [l for l in dict.fromkeys([original, *idiomas]) if l]
    blocos, lingua_ok, motivo = [], None, "no subtitles available"
    with tempfile.TemporaryDirectory() as tmp:
        for i, lingua in enumerate(linguas):
            if i:
                time.sleep(3)
            r = run(["--skip-download", "--write-subs", "--write-auto-subs",
                     "--sub-langs", lingua, "--sub-format", "vtt",
                     "-o", os.path.join(tmp, "%(id)s.%(ext)s"), url])
            arquivos = glob.glob(os.path.join(tmp, "*.vtt"))
            if arquivos:
                blocos, lingua_ok = vtt_para_blocos(arquivos[0]), lingua
                break
            if "429" in r.stderr:
                motivo = "HTTP 429 (YouTube rate-limited); do not retry"
                break
    cab.append(f"LEGENDA: {lingua_ok or '-'}")
    corpo = "\n".join(blocos)
    if max_chars and len(corpo) > max_chars:
        corpo = corpo[:max_chars] + f"\n[... truncated at {max_chars} characters]"
    out = "\n".join(cab) + "\n\n" + (corpo if blocos else f"SEM_TRANSCRICAO: {motivo}") + "\n"
    if saida:
        os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
        open(saida, "w", encoding="utf-8").write(out)
        print(f"OK {saida} legenda={lingua_ok or '-'} blocos={len(blocos)}")
    else:
        sys.stdout.write(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("alvo", nargs="?")
    p.add_argument("--buscar")
    p.add_argument("--idiomas", default="en,pt", help="Comma-separated fallback caption languages")
    p.add_argument("--n", type=int, default=5)
    p.add_argument("--saida")
    p.add_argument("--max-chars", type=int, default=0)
    a = p.parse_args()
    if a.buscar:
        buscar(a.buscar, a.n)
    elif a.alvo:
        alvo = a.alvo if a.alvo.startswith("http") else f"https://www.youtube.com/watch?v={a.alvo}"
        legenda(alvo, a.saida, a.max_chars, [s.strip() for s in a.idiomas.split(",") if s.strip()])
    else:
        p.error("Provide <url> or --buscar")


if __name__ == "__main__":
    main()