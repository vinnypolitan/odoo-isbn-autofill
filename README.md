# Bookshop ISBN Autofill (Odoo 17/18)

Custom module for a bookshop running Odoo inventory + eCommerce + POS.
Enter an ISBN in the barcode field (or bulk-import rows with a blank
Name) and the product record fills itself in the background.

## What it does
- **Trigger**: on create/write, any product with an ISBN in `barcode`
  is queued for metadata fetch (`x_isbn_fetch_state = pending`).
- **Async worker**: an `ir.cron` job (every 2 min, batch of 40) queries
  the Google Books API and populates **only blank fields**: `name`,
  `description` / `website_description`, `image_1920` (cover download).
  The UI never blocks on the API.
- **Bulk Excel/CSV import**: leave Name blank; the module assigns
  `Pending Metadata - <ISBN>` on create, then the worker overwrites the
  placeholder with the real title. Failed lookups keep the placeholder
  as an audit trail and log `Metadata lookup failed for ISBN: ...` in
  the product Chatter.
- **Affiliate links** (computed, read-only, stored):
  - `x_bookshop_link` -> `https://bookshop.org/a/104487/<print ISBN>`
  - `x_libro_link` -> `https://libro.fm/audiobooks/<audiobook ISBN>?bookstore=...`
    using the dedicated `x_audiobook_isbn` field (audio ISBNs differ
    from print). Empty field = no link = no button.
- **Website product page**: QWeb inheritance places two
  `btn-outline-secondary` buttons directly below Add to Cart
  ("Buy Print on Bookshop.org" / "Buy Audio on Libro.fm"), each
  rendered only when its link exists.

## Install
Copy to your addons path, update apps list, install
"Bookshop ISBN Autofill". Depends on `website_sale` + `stock`.
Tested layout targets Odoo 17; v18 compatible (field/xpath names
unchanged in this scope).
