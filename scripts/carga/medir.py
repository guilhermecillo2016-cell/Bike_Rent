"""
scripts/carga/medir.py
------------------------
Mede RNF-06 e RNF-07 ([C18]) nas duas implementações, no mesmo computador:
sobe o servidor real (servidor.py), roda o Locust sem interface
(locustfile.py), lê os percentis do CSV e confere as metas:

- RNF-06: p95 de POST /webclient/qr/validar e de POST /webclient/locacoes
  (início de corrida) abaixo de 500 ms;
- RNF-07: pelo menos 100 req/s na mistura, sem erro.

    python scripts/carga/medir.py                         # memória e PostgreSQL, 120 req/s por 60 s
    python scripts/carga/medir.py --persistencia memoria --duracao 30

Os CSVs do Locust ficam em scripts/carga/resultados/ (fora do git).
"""

import argparse
import csv
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parents[2]
PASTA = Path(__file__).resolve().parent
RESULTADOS = PASTA / "resultados"

META_P95_MS = 500
META_RPS = 100
ROTAS_RNF06 = ("POST /webclient/qr/validar", "POST /webclient/locacoes")


def _esperar_servidor(url: str, processo, limite_s: float = 60) -> None:
    fim = time.time() + limite_s
    while time.time() < fim:
        if processo.poll() is not None:
            raise RuntimeError("o servidor terminou antes de responder")
        try:
            if httpx.get(f"{url}/webclient/estacoes", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise RuntimeError("o servidor não respondeu a tempo")


def _ler_estatisticas(prefixo: Path) -> dict:
    with open(f"{prefixo}_stats.csv", newline="", encoding="utf-8") as f:
        linhas = {l["Name"]: l for l in csv.DictReader(f)}
    resumo = {}
    for nome, l in linhas.items():
        resumo[nome] = {
            "requisicoes": int(l["Request Count"]),
            "falhas": int(l["Failure Count"]),
            "rps": float(l["Requests/s"]),
            "p50": float(l["50%"]),
            "p95": float(l["95%"]),
            "p99": float(l["99%"]),
        }
    return resumo


def medir(persistencia: str, usuarios: int, ritmo: float, duracao: int, porta: int,
          rotulo: str) -> dict:
    RESULTADOS.mkdir(exist_ok=True)
    url = f"http://127.0.0.1:{porta}"
    servidor = subprocess.Popen(
        [sys.executable, str(PASTA / "servidor.py"), "--persistencia", persistencia, "--porta", str(porta)],
        cwd=RAIZ,
    )
    try:
        _esperar_servidor(url, servidor)
        prefixo = RESULTADOS / f"{persistencia}_{rotulo}"
        arquivo_dados = RESULTADOS / f"dados_{persistencia}_{rotulo}.json"
        # Preparo FORA do tempo medido (cadastro/login usam bcrypt e levam ~25 s).
        subprocess.run([sys.executable, str(PASTA / "dados.py"), "-H", url, "-o", str(arquivo_dados),
                        "--ciclistas", str(max(usuarios, 1))], cwd=RAIZ, check=True)
        ambiente = {**os.environ, "CARGA_RPS_POR_USUARIO": str(ritmo),
                    "CARGA_DADOS": str(arquivo_dados)}
        subprocess.run(
            [sys.executable, "-m", "locust", "-f", str(PASTA / "locustfile.py"), "--headless",
             "-H", url, "-u", str(usuarios), "-r", str(usuarios), "-t", f"{duracao}s",
             "--csv", str(prefixo), "--only-summary", "--loglevel", "WARNING"],
            cwd=RAIZ, env=ambiente, check=False,
        )
        return _ler_estatisticas(prefixo)
    finally:
        servidor.terminate()
        servidor.wait(timeout=30)


def avaliar(resumo: dict) -> dict:
    total = resumo["Aggregated"]
    p95 = {rota: resumo[rota]["p95"] for rota in ROTAS_RNF06 if rota in resumo}
    return {
        "rnf06_ok": len(p95) == len(ROTAS_RNF06) and all(v < META_P95_MS for v in p95.values()),
        "rnf07_ok": total["rps"] >= META_RPS and total["falhas"] == 0,
        "p95_rnf06": p95,
        "rps": total["rps"],
        "falhas": total["falhas"],
    }


def tabela(persistencia: str, rotulo: str, resumo: dict) -> str:
    linhas = [f"\n### {persistencia} ({rotulo})",
              "| Rota | Requisições | Erros | req/s | p50 (ms) | p95 (ms) | p99 (ms) |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for nome, d in sorted(resumo.items(), key=lambda kv: kv[0] == "Aggregated"):
        nome_tabela = "**Total (mistura)**" if nome == "Aggregated" else f"`{nome}`"
        taxa = f"{d['falhas']} ({100 * d['falhas'] / d['requisicoes']:.2f}%)" if d["requisicoes"] else "0"
        linhas.append(f"| {nome_tabela} | {d['requisicoes']} | {taxa} | {d['rps']:.1f} | "
                      f"{d['p50']:.0f} | {d['p95']:.0f} | {d['p99']:.0f} |")
    return "\n".join(linhas)


def main() -> int:
    parser = argparse.ArgumentParser(description="Medição de RNF-06 e RNF-07")
    parser.add_argument("--persistencia", choices=("memoria", "postgres", "ambas"), default="ambas")
    parser.add_argument("--usuarios", type=int, default=60)
    parser.add_argument("--ritmo", type=float, default=2.0, help="tarefas por segundo por usuário")
    parser.add_argument("--duracao", type=int, default=60, help="segundos de carga")
    parser.add_argument("--leve", action="store_true", help="também mede com 5 usuários (referência)")
    parser.add_argument("--porta", type=int, default=8001)
    args = parser.parse_args()

    modos = ("memoria", "postgres") if args.persistencia == "ambas" else (args.persistencia,)
    print(f"Máquina: {platform.platform()} | {platform.processor()} | {os.cpu_count()} CPUs lógicas")
    print(f"Python {platform.python_version()} | uvicorn 1 worker | "
          f"{args.usuarios} usuários x {args.ritmo} tarefas/s por {args.duracao}s")
    tudo_ok = True
    for modo in modos:
        rodadas = [("carga", args.usuarios)] + ([("leve", 5)] if args.leve else [])
        for rotulo, usuarios in rodadas:
            resumo = medir(modo, usuarios, args.ritmo, args.duracao, args.porta, rotulo)
            print(tabela(modo, rotulo, resumo))
            if rotulo == "carga":
                resultado = avaliar(resumo)
                print(f"RNF-06 (p95 < {META_P95_MS} ms): {'OK' if resultado['rnf06_ok'] else 'NÃO'}"
                      f" | RNF-07 (>= {META_RPS} req/s, sem erro): {'OK' if resultado['rnf07_ok'] else 'NÃO'}")
                tudo_ok &= resultado["rnf06_ok"] and resultado["rnf07_ok"]
    return 0 if tudo_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
