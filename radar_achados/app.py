"""Busca ofertas declaradas no Mercado Livre e as encaminha para revisão."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
MELI_API = "https://api.mercadolibre.com/sites/MLB/search"
AIRTABLE_API = "https://api.airtable.com/v0"


def read_config() -> dict[str, Any]:
    with CONFIG_PATH.open(encoding="utf-8") as file:
        return json.load(file)


def request_json(url: str, *, headers: dict[str, str], method: str = "GET", body: dict | None = None) -> Any:
    payload = json.dumps(body).encode("utf-8") if body is not None else None
    request = Request(url, data=payload, headers=headers, method=method)
    try:
        with urlopen(request, timeout=25) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"API respondeu HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Falha de conexão com {url}: {exc.reason}") from exc


def fetch_marketplace(query: str, token: str, limit: int) -> list[dict[str, Any]]:
    url = f"{MELI_API}?{urlencode({'q': query, 'limit': limit})}"
    data = request_json(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    return data.get("results", [])


def score_item(item: dict[str, Any], min_discount: float) -> dict[str, Any] | None:
    price = item.get("price")
    old_price = item.get("original_price")
    if not isinstance(price, (int, float)) or not isinstance(old_price, (int, float)) or old_price <= price or price <= 0:
        return None

    discount = round((old_price - price) / old_price * 100, 2)
    if discount < min_discount:
        return None

    score = min(70, int(discount * 2))
    shipping = item.get("shipping") or {}
    if shipping.get("free_shipping"):
        score += 10
    seller = item.get("seller") or {}
    reputation = seller.get("seller_reputation") or {}
    if reputation.get("power_seller_status") in {"gold", "platinum"}:
        score += 10
    if item.get("condition") == "new":
        score += 10

    return {
        "External ID": str(item.get("id", "")),
        "Marketplace": "Mercado Livre",
        "Título": str(item.get("title", ""))[:250],
        "Preço": float(price),
        "Preço anterior": float(old_price),
        "Desconto (%)": discount,
        "Link do produto": item.get("permalink", ""),
        "Link afiliado": "",
        "Imagem": item.get("thumbnail", ""),
        "Pontuação": min(score, 100),
        "Status": "Pendente de revisão",
        "Detectado em": datetime.now(timezone.utc).isoformat(),
    }


def airtable_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}


def airtable_list_records(base_id: str, table: str, token: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    offset = None
    while True:
        query = {"pageSize": 100}
        if offset:
            query["offset"] = offset
        url = f"{AIRTABLE_API}/{base_id}/{table}?{urlencode(query)}"
        data = request_json(url, headers=airtable_headers(token))
        records.extend(data.get("records", []))
        offset = data.get("offset")
        if not offset:
            return records


def airtable_create_records(base_id: str, table: str, token: str, offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    created: list[dict[str, Any]] = []
    for start in range(0, len(offers), 10):
        rows = offers[start : start + 10]
        url = f"{AIRTABLE_API}/{base_id}/{table}"
        data = request_json(url, headers=airtable_headers(token), method="POST", body={
            "records": [{"fields": offer} for offer in rows], "typecast": True,
        })
        created.extend(data.get("records", []))
    return created


def save_new_offers(offers: list[dict[str, Any]], token: str, base_id: str, table: str) -> list[dict[str, Any]]:
    existing = airtable_list_records(base_id, table, token)
    seen = {str((record.get("fields") or {}).get("External ID", "")) for record in existing}
    fresh = [offer for offer in offers if offer["External ID"] and offer["External ID"] not in seen]
    return airtable_create_records(base_id, table, token, fresh) if fresh else []


def send_telegram(token: str, chat_id: str, records: list[dict[str, Any]]) -> None:
    if not records:
        return
    lines = ["🧭 Radar de Achados — novos candidatos para revisar", "Descontos declarados no anúncio; confira preço e condições antes de divulgar.", ""]
    for record in records[:12]:
        fields = record.get("fields") or {}
        price = fields.get("Preço", 0)
        discount = fields.get("Desconto (%)", 0)
        title = str(fields.get("Título", "Oferta"))[:95]
        url = fields.get("Link do produto", "")
        lines.append(f"• {title}\n  R$ {price:.2f} | {discount}% indicado | revisão pendente\n  {url}")
    text = "\n".join(lines)
    request_json(f"https://api.telegram.org/bot{token}/sendMessage", headers={"Content-Type": "application/json"}, method="POST", body={
        "chat_id": chat_id, "text": text, "disable_web_page_preview": True,
    })


def validate_config(config: dict[str, Any]) -> list[str]:
    errors = []
    if not isinstance(config.get("queries"), list) or not config["queries"]:
        errors.append("config.json precisa conter ao menos uma busca em `queries`.")
    if not 1 <= int(config.get("limit_per_query", 20)) <= 50:
        errors.append("limit_per_query deve estar entre 1 e 50.")
    if float(config.get("minimum_discount_percent", 10)) < 0:
        errors.append("minimum_discount_percent não pode ser negativo.")
    return errors


def main() -> int:
    try:
        config = read_config()
        errors = validate_config(config)
        if errors:
            print("Configuração inválida:\n- " + "\n- ".join(errors), file=sys.stderr)
            return 2
        if "--check-config" in sys.argv:
            print(f"Configuração válida: {len(config['queries'])} buscas; fonte inicial: Mercado Livre.")
            return 0

        token = os.getenv("MELI_ACCESS_TOKEN", "").strip()
        if not token:
            print("MELI_ACCESS_TOKEN ausente. Nada foi enviado; configure o secret para ativar a busca.")
            return 0

        candidates: dict[str, dict[str, Any]] = {}
        limit = int(config.get("limit_per_query", 20))
        minimum = float(config.get("minimum_discount_percent", 10))
        for query in config["queries"]:
            for item in fetch_marketplace(str(query), token, limit):
                offer = score_item(item, minimum)
                if offer:
                    candidates[offer["External ID"]] = offer

        offers = sorted(candidates.values(), key=lambda row: (row["Pontuação"], row["Desconto (%)"]), reverse=True)
        airtable_token = os.getenv("AIRTABLE_TOKEN", "").strip()
        base_id = os.getenv("AIRTABLE_BASE_ID", "").strip()
        table = os.getenv("AIRTABLE_TABLE_NAME", "Ofertas").strip()
        telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

        if not all((airtable_token, base_id)):
            print(f"Busca concluída: {len(offers)} candidatos. Airtable não configurado; nenhuma mensagem será enviada.")
            print(json.dumps(offers[:10], ensure_ascii=False, indent=2))
            return 0

        new_records = save_new_offers(offers, airtable_token, base_id, table)
        if telegram_token and chat_id:
            send_telegram(telegram_token, chat_id, new_records)
        print(f"Busca concluída: {len(offers)} candidatos; {len(new_records)} novos registros salvos.")
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"Execução interrompida: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
