"""
Writes the empty import workbook for a new salon (docs/DECISIONS.md § "Salon
onboarding", "Template"). Never touches the database and never overwrites a
file.

The output path is inside the container. To get the file into a Windows folder,
from PowerShell in the repository root:

    $name = "salon-magnolia.xlsx"
    $target = "D:\\salons\\$name"
    if (Test-Path $target) { "Already exists: $target" } else {
        docker compose exec backend python manage.py create_salon_template `
            --languages ka ru en --main-language ka --output "/tmp/$name"
        if ($LASTEXITCODE -eq 0) {
            docker compose cp "backend:/tmp/$name" $target
            docker compose exec backend rm "/tmp/$name"
        }
    }
"""

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.i18n import SUPPORTED_LANGUAGES
from tenants.salon_import.template import build_template


class Command(BaseCommand):
    help = "Write the empty import workbook (.xlsx) for a new salon."

    def add_arguments(self, parser: CommandParser) -> None:
        known = ", ".join(SUPPORTED_LANGUAGES)
        parser.add_argument(
            "--languages",
            nargs="+",
            required=True,
            metavar="CODE",
            help=f"The languages of the site, separated by spaces: {known}.",
        )
        parser.add_argument(
            "--main-language", required=True, metavar="CODE", help="One of --languages."
        )
        parser.add_argument(
            "--output", required=True, metavar="PATH", help="A new .xlsx file in the container."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        output: str = options["output"]
        if "\\" in output:
            raise CommandError(
                "The output path is inside the container, for example /tmp/salon.xlsx."
            )
        path = Path(output)
        if path.suffix != ".xlsx":
            raise CommandError("The output file name must end in .xlsx.")
        try:
            data = build_template(options["languages"], options["main_language"])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        try:
            with path.open("xb") as file:
                file.write(data)
        except FileExistsError as exc:
            raise CommandError(f"{path} already exists. Choose another name.") from exc
        except OSError as exc:
            raise CommandError(f"Cannot write {path}: {exc.strerror}.") from exc
        self.stdout.write(f"Written: {path}")
