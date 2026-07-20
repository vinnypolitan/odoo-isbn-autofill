{
    "name": "Bookshop ISBN Autofill",
    "summary": "Auto-populate product metadata from Google Books by ISBN, "
               "with Bookshop.org and Libro.fm affiliate buttons on the "
               "website product page.",
    "version": "17.0.1.0.0",
    "category": "Website/eCommerce",
    "license": "OPL-1",
    "depends": ["website_sale", "stock"],
    "data": [
        "views/product_template_views.xml",
        "views/website_templates.xml",
        "data/ir_cron.xml",
    ],
    "installable": True,
    "application": False,
}
