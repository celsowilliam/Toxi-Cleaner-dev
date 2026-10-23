"""Gera o CÓDIGO DA EQUIPE (e o SQL para o Supabase) na máquina do dono. Usada para criar e para rotacionar o código.

Uso:  python tools/gerar_codigo_equipe.py [--url URL_DO_SUPABASE --chave ANON_KEY] [--saida-sql arquivo.sql]

O que faz:
  1. Sorteia um código forte e legível (4 blocos de 5 caracteres, sem 0/O/1/I): 100 bits de aleatoriedade.
  2. IMPRIME O CÓDIGO UMA ÚNICA VEZ na tela. Ele nunca é gravado em arquivo nem em log: anote num gerenciador de senhas.
  3. Imprime o SQL com SÓ o hash salgado (sha256(salt || código)) e o salt. O código em claro não está no SQL.
     Cole o SQL no SQL Editor do Supabase logado na SUA conta (com 2FA). É essa conta que prova que é o dono: o código
     da equipe, o GCID e o nome não dão acesso a esta operação (a função não tem permissão para a API).
  4. Com --url e --chave, imprime também a "string de pareamento" (TG1.…) que os admins colam no app, uma vez.
     A string contém o código: passe em canal privado, não salve em arquivo.

Este arquivo pode ficar no repositório: não contém segredo e é inútil sem acesso ao banco do dono.
"""
import argparse
import hashlib
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 32 símbolos, sem 0/O/1/I (e sem pares fáceis de confundir ao digitar).
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
BLOCOS, TAMANHO_BLOCO = 4, 5
TAMANHO_SALT = 16


def gerar_codigo(sorteio=secrets.choice) -> str:
    """Ex.: 'K7QXM-4TZ9B-HN2WC-R8VDP'."""
    return "-".join("".join(sorteio(ALFABETO) for _ in range(TAMANHO_BLOCO)) for _ in range(BLOCOS))


def gerar_salt(n: int = TAMANHO_SALT) -> bytes:
    return secrets.token_bytes(n)


def calcular_hash(salt: bytes, codigo: str) -> bytes:
    """Igual ao do servidor: sha256(salt || código em UTF-8)."""
    return hashlib.sha256(salt + codigo.encode("utf-8")).digest()


def montar_sql(salt: bytes, hash_: bytes) -> str:
    """SQL de criar/rotacionar: só salt e hash em hex (nunca o código)."""
    return ("-- Cola no SQL Editor do Supabase (conta do dono). Cria o código da equipe ou ROTACIONA (o antigo para de valer).\n"
            f"select public.equipe_definir_codigo(decode('{salt.hex()}', 'hex'), decode('{hash_.hex()}', 'hex'));\n")


def main(argv=None, escrever=print) -> int:
    ap = argparse.ArgumentParser(description="Gera o código da equipe e o SQL (só hash salgado) para o dono rodar no Supabase.")
    ap.add_argument("--url", help="URL do projeto Supabase (para imprimir a string de pareamento)")
    ap.add_argument("--chave", help="anon key do projeto (para imprimir a string de pareamento)")
    ap.add_argument("--saida-sql", help="grava o SQL (só hash+salt, sem o código) neste arquivo")
    args = ap.parse_args(argv)
    if bool(args.url) != bool(args.chave):
        ap.error("informe --url e --chave juntos")

    codigo = gerar_codigo()
    salt = gerar_salt()
    sql = montar_sql(salt, calcular_hash(salt, codigo))
    if args.saida_sql:
        Path(args.saida_sql).write_text(sql, encoding="utf-8")        # só hash + salt

    escrever("=" * 64)
    escrever("CÓDIGO DA EQUIPE (aparece UMA vez; anote num gerenciador de senhas):")
    escrever(f"\n    {codigo}\n")
    escrever("=" * 64)
    escrever("\nSQL para colar no SQL Editor do Supabase (só hash salgado; o código NÃO está aqui):\n")
    escrever(sql)
    if args.url:
        from toxigarga_core.cofre.pareamento import montar_string

        escrever("String de pareamento para os admins colarem no app (contém o código; canal privado):\n")
        escrever(montar_string(args.url, args.chave, codigo) + "\n")
    else:
        escrever("Para gerar a string de pareamento dos admins, rode de novo com --url e --chave "
                 "(isso sorteia OUTRO código; use um só por rodada).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
