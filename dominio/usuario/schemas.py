"""
dominio/usuario/schemas.py
----------------------------
Schemas (formato dos dados) do domínio Usuario — Histórias:
"Cadastrar" (1) e base para "Vincular Método de Pagamento" (3),
já que essa história exige um ciclista autenticado.
"""

import re
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from dominio import tamanhos
from servicos_tecnicos.banco_de_dados.enums import PapelUsuario


class UsuarioCreate(BaseModel):
    nome: str = Field(max_length=tamanhos.USUARIO_NOME)
    email: EmailStr = Field(max_length=tamanhos.USUARIO_EMAIL)
    senha: str = Field(min_length=6)
    cpf: str
    telefone: str = Field(max_length=tamanhos.USUARIO_TELEFONE)
    endereco: Optional[str] = Field(default=None, max_length=tamanhos.USUARIO_ENDERECO)

    @field_validator("cpf")
    @classmethod
    def _cpf_cabe(cls, cpf: str) -> str:
        """CHAR(11): com ou sem pontuação, não pode passar de 11 dígitos
        (422). Menos de 11 continua caindo na validação do CPF (400)."""
        if len(re.sub(r"\D", "", cpf)) > tamanhos.USUARIO_CPF:
            raise ValueError(f"O CPF tem {tamanhos.USUARIO_CPF} dígitos")
        return cpf


class AdminCreate(BaseModel):
    """Cadastro de administrador — só o essencial (Pessoa: nome/email/senha).
    Sem CPF/telefone: administrador não é um ciclista."""

    nome: str = Field(max_length=tamanhos.USUARIO_NOME)
    email: EmailStr = Field(max_length=tamanhos.USUARIO_EMAIL)
    senha: str = Field(min_length=6)


class OperadorCreate(AdminCreate):
    """Cadastro de operador de campo, feito por um administrador.
    Mesmos campos do administrador (nome, e-mail e senha), sem matrícula:
    o diagrama de projeto não tem esse campo em Usuario."""


class UsuarioPublic(BaseModel):
    nome: str
    email: EmailStr
    cpf: Optional[str] = None  # sempre mascarado antes de sair pela API — ver service.mask_cpf
    telefone: Optional[str] = None
    endereco: Optional[str] = None
    papel: PapelUsuario


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    email: Optional[str] = None
