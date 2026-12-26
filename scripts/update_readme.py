#!/usr/bin/env python3
"""Update README.md with a deterministic daily literary quote from data/quotes.json.

Uses only the Python 3 standard library (zero external dependencies).
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]
    ZoneInfoNotFoundError = Exception  # type: ignore[assignment,misc]

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_QUOTES_PATH = REPO_ROOT / "data" / "quotes.json"
DEFAULT_README_PATH = REPO_ROOT / "README.md"

START_MARKER = "<!-- DAILY-QUOTE:START -->"
END_MARKER = "<!-- DAILY-QUOTE:END -->"
TIMEZONE_NAME = "America/Guayaquil"
UNIX_EPOCH = date(1970, 1, 1)


def get_ecuador_timezone() -> timezone:
    """Return the America/Guayaquil timezone (UTC-5) with stdlib fallback."""
    if ZoneInfo is not None:
        try:
            return ZoneInfo(TIMEZONE_NAME)  # type: ignore[return-value]
        except ZoneInfoNotFoundError:
            pass
    return timezone(timedelta(hours=-5), name=TIMEZONE_NAME)


def get_today_in_ecuador() -> date:
    """Return the current calendar date in America/Guayaquil (UTC-5)."""
    return datetime.now(get_ecuador_timezone()).date()


def parse_iso_date(value: str) -> date:
    """Parse a YYYY-MM-DD string into a date object."""
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Fecha inválida '{value}'. Usa el formato YYYY-MM-DD."
        ) from exc


def load_quotes(path: Path) -> list[dict[str, Any]]:
    """Load and perform basic structural checks on the quotes catalog."""
    if not path.is_file():
        raise FileNotFoundError(f"No se encontró el catálogo de citas: {path}")

    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)

    if not isinstance(data, list) or not data:
        raise ValueError("El archivo de citas debe contener una lista JSON no vacía.")

    required_fields = {"id", "quote", "lang", "original_lang", "author", "book", "year"}
    for idx, entry in enumerate(data):
        if not isinstance(entry, dict) or not required_fields.issubset(entry.keys()):
            raise ValueError(f"Entrada inválida en el índice {idx}: faltan campos requeridos.")

    return data


def format_year(year: int) -> str:
    """Format positive CE years normally and negative BCE years as '<N> a. C.'."""
    if year < 0:
        return f"{abs(year)} a. C."
    return str(year)


def render_quote_markdown(entry: dict[str, Any]) -> str:
    """Render a quote entry as a clean classic Markdown blockquote."""
    quote_text = " ".join(str(entry["quote"]).strip().splitlines())
    author = str(entry["author"]).strip()
    book = str(entry["book"]).strip()
    year_str = format_year(int(entry["year"]))

    return (
        f"> *“{quote_text}”*\n"
        f">\n"
        f"> — **{author}**, *{book}* ({year_str})"
    )


def select_quote(
    quotes: list[dict[str, Any]],
    *,
    target_date: date | None = None,
    index: int | None = None,
    use_random: bool = False,
    current_block: str | None = None,
) -> tuple[int, dict[str, Any], str]:
    """Select a quote index, entry, and human-readable selection reason."""
    total = len(quotes)

    if index is not None:
        if index < 0 or index >= total:
            raise ValueError(
                f"Índice fuera de rango: {index}. Debe estar entre 0 y {total - 1}."
            )
        return index, quotes[index], f"index={index}"

    if use_random:
        rng = random.SystemRandom()
        candidates = list(range(total))
        if current_block and total > 1:
            filtered = [
                i for i in candidates if render_quote_markdown(quotes[i]) != current_block.strip()
            ]
            if filtered:
                candidates = filtered
        chosen = rng.choice(candidates)
        return chosen, quotes[chosen], "random"

    effective_date = target_date or get_today_in_ecuador()
    days_since_epoch = (effective_date - UNIX_EPOCH).days
    chosen = days_since_epoch % total
    return chosen, quotes[chosen], f"date={effective_date.isoformat()} (days={days_since_epoch})"


def extract_current_block(readme_text: str) -> str | None:
    """Extract existing content between START_MARKER and END_MARKER if present."""
    pattern = re.compile(
        rf"{re.escape(START_MARKER)}\s*(.*?)\s*{re.escape(END_MARKER)}",
        re.DOTALL,
    )
    match = pattern.search(readme_text)
    return match.group(1) if match else None


def update_readme_content(readme_text: str, rendered_block: str) -> str:
    """Safely replace only the content between the daily quote markers.

    If markers are absent, appends a clean section at the end without altering
    any existing content.
    """
    has_start = START_MARKER in readme_text
    has_end = END_MARKER in readme_text

    if has_start != has_end:
        raise ValueError(
            f"Marcadores incompletos en README.md: asegúrate de que existan tanto "
            f"{START_MARKER} como {END_MARKER}."
        )

    wrapped_block = f"{START_MARKER}\n{rendered_block}\n{END_MARKER}"

    if has_start and has_end:
        start_pos = readme_text.index(START_MARKER)
        end_pos = readme_text.index(END_MARKER)
        if end_pos < start_pos:
            raise ValueError(
                f"Orden inválido de marcadores en README.md: {END_MARKER} aparece antes de {START_MARKER}."
            )
        return (
            readme_text[:start_pos]
            + wrapped_block
            + readme_text[end_pos + len(END_MARKER) :]
        )

    base = readme_text.rstrip("\n")
    if base:
        return f"{base}\n\n{wrapped_block}\n"
    return f"{wrapped_block}\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Actualiza README.md con una cita literaria diaria desde data/quotes.json."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--date",
        type=parse_iso_date,
        help="Fecha en formato YYYY-MM-DD para selección determinista (por defecto: hoy en America/Guayaquil).",
    )
    mode_group.add_argument(
        "--index",
        type=int,
        help="Índice (base 0) de la cita a seleccionar del catálogo.",
    )
    mode_group.add_argument(
        "--random",
        action="store_true",
        help="Selecciona una cita aleatoria del catálogo.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra la cita seleccionada y el bloque Markdown sin modificar README.md.",
    )
    parser.add_argument(
        "--quotes",
        type=Path,
        default=DEFAULT_QUOTES_PATH,
        help=f"Ruta al catálogo JSON (por defecto: {DEFAULT_QUOTES_PATH}).",
    )
    parser.add_argument(
        "--readme",
        type=Path,
        default=DEFAULT_README_PATH,
        help=f"Ruta al archivo README.md (por defecto: {DEFAULT_README_PATH}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    quotes = load_quotes(args.quotes)
    readme_text = args.readme.read_text(encoding="utf-8") if args.readme.exists() else ""
    current_block = extract_current_block(readme_text)

    chosen_idx, entry, reason = select_quote(
        quotes,
        target_date=args.date,
        index=args.index,
        use_random=args.random,
        current_block=current_block,
    )
    rendered = render_quote_markdown(entry)
    updated_readme = update_readme_content(readme_text, rendered)

    print(
        f"Cita seleccionada: id={entry['id']} (index={chosen_idx}/{len(quotes) - 1}, "
        f"lang={entry['lang']}, original_lang={entry['original_lang']}, {reason})"
    )
    print(rendered)

    if args.dry_run:
        changed = updated_readme != readme_text
        print(f"\n[dry-run] README.md {'se actualizaría' if changed else 'no tendría cambios'}.")
        return 0

    if updated_readme != readme_text:
        args.readme.write_text(updated_readme, encoding="utf-8")
        print(f"\nREADME.md actualizado correctamente: {args.readme}")
    else:
        print(f"\nREADME.md ya estaba actualizado (sin cambios): {args.readme}")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # pragma: no cover
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
