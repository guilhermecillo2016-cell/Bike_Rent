"""
scripts/carga/servidor.py
---------------------------
Sobe o servidor real (uvicorn, 1 worker) para a medição de carga ([C18]).

    python scripts/carga/servidor.py --persistencia memoria  --porta 8001
    python scripts/carga/servidor.py --persistencia postgres --porta 8001

Com `postgres`, usa SEMPRE o banco bike_rent_test (mesma conexão do .env,
outro banco): aplica as migrações e esvazia as tabelas antes de subir. O banco
bike_rent nunca recebe dados de carga. A URL fica só no ambiente deste
processo; nada dela é impresso.
"""

import argparse
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

BANCO_DE_CARGA = "bike_rent_test"
TABELAS = (
    "comprovante_viagem", "reporte_avaria", "pagamento", "locacao", "pacote_minutos",
    "cartao", "redistribuicao_item", "redistribuicao_frota", "evento_auditoria",
    "bicicleta", "estacao", "usuario",
)


def preparar_banco_de_carga() -> None:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from servicos_tecnicos.banco_de_dados.postgres.conexao import criar_engine, url_do_banco

    url = url_do_banco(BANCO_DE_CARGA)
    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "migracoes"))
    config.attributes["url"] = url
    config.attributes["configurar_log"] = False
    command.upgrade(config, "head")

    engine = criar_engine(url)
    with engine.begin() as c:
        c.execute(text(f"TRUNCATE {', '.join(TABELAS)} RESTART IDENTITY CASCADE"))
    engine.dispose()
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--persistencia", choices=("memoria", "postgres"), required=True)
    parser.add_argument("--porta", type=int, default=8001)
    args = parser.parse_args()

    os.chdir(RAIZ)
    from dotenv import load_dotenv

    load_dotenv(RAIZ / ".env")
    os.environ["PERSISTENCIA"] = args.persistencia
    os.environ.setdefault("IOT_MODO", "sucesso")  # trava simulada: abre na hora
    if args.persistencia == "postgres":
        preparar_banco_de_carga()

    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=args.porta, workers=1,
                log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
