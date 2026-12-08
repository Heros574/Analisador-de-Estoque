"""Aplicação FastAPI para o dashboard web de consulta gerencial.

Expõe os mesmos métodos da Fachada Python, reutilizando services e regras
de negócio existentes. Somente leitura — nenhuma escrita direta pelo cliente.

Execução:
    uvicorn gestao_estoque.api.web.main:app --reload --port 8000
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from gestao_estoque import config

from gestao_estoque.api.web.routes import router

app = FastAPI(
    title="Analisador de Estoque — Dashboard Web",
    version=config.APP_VERSAO,
    description="API de consulta gerencial para o dashboard web. Somente leitura.",
)

# CORS: permite chamadas do frontend web (ajustar origem em produção)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Em produção, restringir ao domínio do dashboard
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


@app.get("/health")
def health():
    """Endpoint de saúde para load balancer / monitoramento."""
    return {"status": "ok"}


@app.get("/")
def root():
    return {
        "nome": "Analisador de Estoque — Dashboard Web",
        "versao": config.APP_VERSAO,
        "documentacao": "/docs",
    }