"""
Deletes the customer data of the demo salon (slug "bella-demo"):
appointments, payments, guest tokens, notifications, reviews, customers and
client accounts. Keeps the salon and its catalogue, its admin accounts with
their Customers, the platform `User` rows and the daily assistant counters;
with --keep-account, also that client account and its Customer
(docs/DECISIONS.md § "Demo salon"). Development only; deletes only with
--yes.
"""

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from tenants.demo import bella_demo


class Command(BaseCommand):
    help = 'Delete the customer data of the "bella-demo" salon (DEBUG only, needs --yes).'

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--yes", action="store_true", help="Actually delete; without it, only show the plan."
        )
        parser.add_argument(
            "--keep-account",
            metavar="EMAIL",
            help="Keep this client account and its Customer; without it, none is kept.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("reset_bella_demo runs only with DEBUG on.")
        keep_email: str | None = options["keep_account"]
        try:
            if not options["yes"]:
                plan = bella_demo.plan_bella_demo_reset(keep_email)
                self._write_plan(plan)
                counts = plan.counts
            else:
                counts = bella_demo.reset_bella_demo(keep_email)
                self.stdout.write(f"Deleted from {bella_demo.SALON_SLUG}:")
        except bella_demo.DemoDataError as exc:
            raise CommandError(str(exc)) from exc
        for label, count in counts.items():
            self.stdout.write(f"  {label}: {count}")

    def _write_plan(self, plan: bella_demo.ResetPlan) -> None:
        """Everything above the row counts. The first line repeats
        --keep-account: --yes alone would delete that account too."""
        if plan.kept_email is None:
            options, kept = "--yes", "none."
        else:
            options = f"--yes --keep-account {plan.kept_email}"
            kept = f"{plan.kept_email}, with its Customer."
        self.stdout.write(
            f"Would delete from {bella_demo.SALON_SLUG} (to delete, run again with {options}):"
        )
        self.stdout.write(f"Kept client account: {kept}")
        if plan.client_emails:
            self.stdout.write("Client accounts to delete:")
            for email in plan.client_emails:
                self.stdout.write(f"  {email}")
        else:
            self.stdout.write("Client accounts to delete: none.")
        self.stdout.write("Rows to delete:")
