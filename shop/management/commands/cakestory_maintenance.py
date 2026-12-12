"""Maintenance command for CakeStory: asset checks, session cleanup, and stale pending order audit."""
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connections
from django.db.utils import OperationalError
from django.utils import timezone

from shop.models import Order, Payment, Product


class Command(BaseCommand):
    help = "Run CakeStory maintenance: verify static images, clear expired sessions, and audit/expire stale pending online orders."

    def add_arguments(self, parser):
        parser.add_argument(
            "--assets-only",
            action="store_true",
            help="Only check static/images files on disk (skip database tasks).",
        )
        parser.add_argument(
            "--expire-pending-hours",
            type=int,
            default=24,
            help="Age in hours after which pending online orders/payments are considered stale (default: 24).",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Apply state changes (mark stale pending orders cancelled and created payments failed). Without this flag, runs in audit/dry-run mode.",
        )

    def handle(self, *args, **options):
        self._check_static_assets()
        if options["assets_only"]:
            return

        if not self._db_reachable():
            self.stderr.write(
                self.style.WARNING(
                    "Database is not reachable; skipping session cleanup, product image DB check, and order audit."
                )
            )
            return

        self._check_product_images()
        call_command("clearsessions")
        self.stdout.write(self.style.SUCCESS("Cleared expired Django sessions."))
        self._audit_stale_pending(
            hours=options["expire_pending_hours"],
            apply_changes=options["apply"],
        )

    def _db_reachable(self) -> bool:
        try:
            connections["default"].ensure_connection()
            return True
        except OperationalError as exc:
            self.stderr.write(self.style.WARNING(f"DB connection failed: {exc}"))
            return False

    def _check_static_assets(self):
        static_images = Path(settings.BASE_DIR) / "static" / "images"
        if not static_images.exists():
            self.stderr.write(self.style.ERROR(f"Missing static/images directory: {static_images}"))
            return

        files = [p for p in static_images.rglob("*") if p.is_file()]
        zero_byte = [p for p in files if p.stat().st_size == 0]
        self.stdout.write(f"Static images on disk: {len(files)} file(s), {len(zero_byte)} zero-byte file(s).")
        for p in zero_byte:
            self.stdout.write(self.style.WARNING(f"  0-byte asset: {p.relative_to(settings.BASE_DIR)}"))

    def _check_product_images(self):
        static_root = Path(settings.BASE_DIR) / "static"
        images_root = static_root / "images"
        missing = []
        empty = []
        for product in Product.objects.exclude(image="").only("id", "name", "image"):
            rel = product.image.lstrip("/")
            target = images_root / rel if not rel.startswith("images/") else static_root / rel
            if not target.exists():
                missing.append((product.id, product.name, product.image))
            elif target.stat().st_size == 0:
                empty.append((product.id, product.name, product.image))

        self.stdout.write(
            f"Product image check: {len(missing)} missing, {len(empty)} zero-byte."
        )
        for pid, name, img in missing[:20]:
            self.stdout.write(self.style.WARNING(f"  Missing image for Product #{pid} ({name}): {img}"))
        for pid, name, img in empty[:20]:
            self.stdout.write(self.style.WARNING(f"  0-byte image for Product #{pid} ({name}): {img}"))

    def _audit_stale_pending(self, hours: int, apply_changes: bool):
        cutoff = timezone.now() - timedelta(hours=hours)
        stale_orders = Order.objects.filter(
            payment_method="online",
            status="pending",
            created_at__lt=cutoff,
        )
        stale_payments = Payment.objects.filter(
            status="created",
            created_at__lt=cutoff,
        )

        order_count = stale_orders.count()
        payment_count = stale_payments.count()
        self.stdout.write(
            f"Stale (> {hours}h) pending online orders: {order_count}; created payments: {payment_count}."
        )

        if apply_changes and (order_count or payment_count):
            updated_orders = stale_orders.update(status="cancelled")
            updated_payments = stale_payments.update(status="failed")
            self.stdout.write(
                self.style.SUCCESS(
                    f"Updated {updated_orders} order(s) to cancelled and {updated_payments} payment(s) to failed."
                )
            )
        elif order_count or payment_count:
            self.stdout.write("Dry-run mode: pass --apply to mark stale pending records cancelled/failed.")
