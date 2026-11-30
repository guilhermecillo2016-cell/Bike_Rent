"""
main.py
-------
Ponto de entrada da aplicação. Sobe o FastAPI, registra as rotas de
Apresentação (WebClient e AdminWeb) e serve o front-end estático.

Rodar:
    uvicorn main:app --reload

Persistência: PERSISTENCIA=memoria (padrão) ou PERSISTENCIA=postgres com
DATABASE_URL (veja README, "Como rodar com PostgreSQL"). No modo postgres, a
conexão é testada ao subir a aplicação.

Depois acesse http://127.0.0.1:8000/ (site do ciclista) e
http://127.0.0.1:8000/gestao.html (área administrativa).
"""

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Precisa rodar antes de importar os módulos abaixo: eles leem
# ADMIN_SECRET/SECRET_KEY de os.getenv() assim que são importados.
load_dotenv()

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from servicos_tecnicos.exceptions import registrar_exception_handlers
from apresentacao import webclient, adminweb, iot, pix, saude
from servicos_tecnicos.banco_de_dados import fabrica


def iniciar_persistencia() -> str:
    """Lê PERSISTENCIA; no modo postgres testa a conexão (falha cedo se o
    banco não responde). Devolve o modo em uso."""
    modo = fabrica.persistencia()
    if modo == "postgres":
        from servicos_tecnicos.banco_de_dados.postgres.conexao import verificar_conexao

        verificar_conexao()
    return modo


@asynccontextmanager
async def ciclo_de_vida(_app):
    iniciar_persistencia()
    yield


app = FastAPI(title="Rota — Bike Sharing API", lifespan=ciclo_de_vida)
registrar_exception_handlers(app)

app.include_router(webclient.router)
app.include_router(adminweb.router)
app.include_router(iot.router)
app.include_router(pix.router)
app.include_router(saude.router)  # antes do front, que ocupa "/"

FRONTEND_DIR = Path(__file__).parent / "apresentacao" / "frontend"
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
