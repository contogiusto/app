"""Nomi scelti dal ristoratore (categorie del menù, sale)."""

from app.errors import Invalid

MAX_NOME = 60


def pulisci_nome(nome: str, di_cosa: str) -> str:
    """Spazi esterni tolti e spazi interni compressi; vuoto o troppo lungo → 422."""
    pulito = " ".join(nome.split())
    if not pulito:
        raise Invalid(f"Scrivi il nome {di_cosa}")
    if len(pulito) > MAX_NOME:
        raise Invalid(f"Il nome {di_cosa} può avere al massimo {MAX_NOME} caratteri")
    return pulito
