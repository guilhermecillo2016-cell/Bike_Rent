"""
scripts/carga/dados.py
------------------------
Prepara os dados da carga pela API do servidor ([C18]), ANTES da medição:
estações, uma bicicleta por ciclista, bicicletas extras sempre disponíveis e
ciclistas com cartão já logados. Cadastrar e logar usa bcrypt (lento de
propósito), por isso isto fica fora do tempo medido.

    python scripts/carga/dados.py -H http://127.0.0.1:8001 -o scripts/carga/resultados/dados.json

O arquivo gerado (tokens de usuários de teste) fica em resultados/, fora do git.
Não importa o Locust (que altera a biblioteca padrão ao ser importado).
"""

import argparse
import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

N_ESTACOES = int(os.getenv("CARGA_ESTACOES", "10"))
N_CICLISTAS = int(os.getenv("CARGA_CICLISTAS", "60"))
N_EXTRAS = int(os.getenv("CARGA_BICICLETAS_EXTRA", "40"))
ADMIN_SECRET = os.getenv("ADMIN_SECRET", "troque-esta-chave-admin")


def cpf_valido(n: int) -> str:
    """CPF válido (dígitos verificadores corretos) a partir de um número."""
    base = [int(d) for d in f"{100000000 + n:09d}"[-9:]]
    for _ in range(2):
        soma = sum(d * p for d, p in zip(base, range(len(base) + 1, 1, -1)))
        resto = (soma * 10) % 11
        base.append(0 if resto == 10 else resto)
    return "".join(map(str, base))


def _entrar(api: httpx.Client, rota: str, email: str) -> dict:
    r = api.post(rota, data={"username": email, "password": "123456"})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def preparar(host: str, n_ciclistas: int = N_CICLISTAS) -> dict:
    """Cria os dados pela API e devolve {"ciclistas": [...], "qr_extras": [...]}."""
    with httpx.Client(base_url=host, timeout=60) as api:
        api.post("/adminweb/register", json={"nome": "Carga", "email": "carga@x.com", "senha": "123456"},
                 headers={"X-Admin-Secret": ADMIN_SECRET}).raise_for_status()
        admin = _entrar(api, "/adminweb/login", "carga@x.com")
        estacoes = []
        for i in range(N_ESTACOES):
            r = api.post("/adminweb/estacoes", json={
                "nome": f"Estação {i}", "endereco": f"Rua {i}", "latitude": -27.6 + i * 0.001,
                "longitude": -48.5, "capacidade_total": 2 * (n_ciclistas + N_EXTRAS) // N_ESTACOES + 2,
            }, headers=admin)
            r.raise_for_status()
            estacoes.append(r.json()["id"])

        def bicicleta(estacao_id):
            r = api.post("/adminweb/bicicletas", json={"estacao_id": estacao_id}, headers=admin)
            r.raise_for_status()
            return r.json()["qr_code"]

        qr_extras = [bicicleta(estacoes[i % N_ESTACOES]) for i in range(N_EXTRAS)]
        ciclistas = []
        for i in range(n_ciclistas):
            email = f"ciclista{i}@carga.com"
            api.post("/webclient/register", json={
                "nome": f"Ciclista {i}", "email": email, "senha": "123456",
                "cpf": cpf_valido(i), "telefone": "48999999999",
            }).raise_for_status()
            cabecalho = _entrar(api, "/webclient/login", email)
            api.post("/webclient/pagamentos", json={
                "numero_cartao": "4111111111111111", "nome_titular": f"Ciclista {i}",
                "validade": "12/30", "cvv": "123",
            }, headers=cabecalho).raise_for_status()
            estacao_id = estacoes[i % N_ESTACOES]
            ciclistas.append({"auth": cabecalho, "qr": bicicleta(estacao_id), "estacao_id": estacao_id})
    return {"ciclistas": ciclistas, "qr_extras": qr_extras}


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepara os dados da carga")
    parser.add_argument("-H", "--host", required=True)
    parser.add_argument("-o", "--saida", required=True)
    parser.add_argument("--ciclistas", type=int, default=N_CICLISTAS)
    args = parser.parse_args()
    Path(args.saida).parent.mkdir(parents=True, exist_ok=True)
    Path(args.saida).write_text(json.dumps(preparar(args.host, args.ciclistas)), encoding="utf-8")


if __name__ == "__main__":
    main()
