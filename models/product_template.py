# -*- coding: utf-8 -*-
"""ISBN -> Google Books metadata autofill + affiliate link generation.

Behaviour (per Bookshop spec):
- When `barcode` (print ISBN) is set on create/write, queue a background
  fetch. Only blank fields are populated; existing data is never clobbered
  (except the "Pending Metadata - <ISBN>" placeholder name, which is always
  replaced by the real title once found).
- Bulk Excel/CSV import: a blank Name is allowed. `create()` assigns the
  placeholder "Pending Metadata - <ISBN>"; the cron worker then fetches the
  real title/synopsis/cover asynchronously so imports stay fast and the UI
  stays responsive. Failed lookups keep the placeholder as an audit trail
  and log a message in the product Chatter.
- Affiliate links are computed, read-only:
    Bookshop.org  -> uses the print ISBN (barcode)
    Libro.fm      -> uses x_audiobook_isbn ONLY (hidden when empty)
"""
import base64
import logging

import requests

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

GOOGLE_BOOKS_URL = "https://www.googleapis.com/books/v1/volumes"
BOOKSHOP_AFFILIATE = "https://bookshop.org/a/104487/{isbn}"
LIBRO_AFFILIATE = "https://libro.fm/audiobooks/{isbn}?bookstore=aberstoatbooks"
PLACEHOLDER = "Pending Metadata - {isbn}"
FETCH_TIMEOUT = 10


class ProductTemplate(models.Model):
    _inherit = "product.template"

    x_audiobook_isbn = fields.Char(
        string="Audiobook ISBN",
        help="Libro.fm audiobook ISBN. The 'Buy Audio' button only renders "
             "when this is set (audio ISBNs differ from print ISBNs).",
    )
    x_bookshop_link = fields.Char(
        string="Bookshop.org Link", compute="_compute_affiliate_links", store=True
    )
    x_libro_link = fields.Char(
        string="Libro.fm Link", compute="_compute_affiliate_links", store=True
    )
    x_isbn_fetch_state = fields.Selection(
        [("pending", "Pending"), ("done", "Done"), ("failed", "Failed")],
        string="ISBN Metadata State", default=False, copy=False,
    )

    # ------------------------------------------------------------------
    # Affiliate links (computed, read-only)
    # ------------------------------------------------------------------
    @api.depends("barcode", "x_audiobook_isbn")
    def _compute_affiliate_links(self):
        for rec in self:
            isbn = (rec.barcode or "").replace("-", "").strip()
            audio = (rec.x_audiobook_isbn or "").replace("-", "").strip()
            rec.x_bookshop_link = BOOKSHOP_AFFILIATE.format(isbn=isbn) if isbn else False
            rec.x_libro_link = LIBRO_AFFILIATE.format(isbn=audio) if audio else False

    # ------------------------------------------------------------------
    # Create / write triggers
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Bulk import support: blank Name + ISBN -> placeholder
            if not vals.get("name") and vals.get("barcode"):
                vals["name"] = PLACEHOLDER.format(isbn=vals["barcode"])
            if vals.get("barcode"):
                vals.setdefault("x_isbn_fetch_state", "pending")
        records = super().create(vals_list)
        return records

    def write(self, vals):
        res = super().write(vals)
        if vals.get("barcode"):
            self.filtered(lambda r: r.barcode).write(
                {"x_isbn_fetch_state": "pending"})
        return res

    # ------------------------------------------------------------------
    # Async worker (ir.cron) - keeps the UI responsive
    # ------------------------------------------------------------------
    @api.model
    def _cron_fetch_pending_isbn_metadata(self, batch=40):
        pending = self.search(
            [("x_isbn_fetch_state", "=", "pending"), ("barcode", "!=", False)],
            limit=batch,
        )
        for product in pending:
            try:
                product._fetch_isbn_metadata()
                product.x_isbn_fetch_state = "done"
            except Exception as exc:  # noqa: BLE001 - chatter + audit trail
                product.x_isbn_fetch_state = "failed"
                product.message_post(
                    body="Metadata lookup failed for ISBN: %s (%s)"
                         % (product.barcode, exc))
                _logger.warning("ISBN fetch failed for %s: %s",
                                product.barcode, exc)
            # each product committed separately so one bad ISBN never
            # rolls back the batch
            self.env.cr.commit()  # pylint: disable=invalid-commit

    # ------------------------------------------------------------------
    # Google Books fetch + field mapping (blank fields only)
    # ------------------------------------------------------------------
    def _fetch_isbn_metadata(self):
        self.ensure_one()
        isbn = (self.barcode or "").replace("-", "").strip()
        resp = requests.get(
            GOOGLE_BOOKS_URL, params={"q": "isbn:%s" % isbn},
            timeout=FETCH_TIMEOUT)
        resp.raise_for_status()
        payload = resp.json()
        if not payload.get("totalItems"):
            raise ValueError("no Google Books match")
        info = payload["items"][0].get("volumeInfo", {})

        vals = {}
        placeholder = PLACEHOLDER.format(isbn=self.barcode)
        title = info.get("title")
        if title and (not self.name or self.name == placeholder):
            vals["name"] = title
        synopsis = info.get("description")
        if synopsis:
            if not self.description:
                vals["description"] = synopsis
            if hasattr(self, "website_description") and not self.website_description:
                vals["website_description"] = synopsis
        image_url = (info.get("imageLinks") or {}).get("thumbnail")
        if image_url and not self.image_1920:
            img = requests.get(
                image_url.replace("http://", "https://"), timeout=FETCH_TIMEOUT)
            img.raise_for_status()
            vals["image_1920"] = base64.b64encode(img.content)
        if vals:
            self.write(vals)
        return vals
