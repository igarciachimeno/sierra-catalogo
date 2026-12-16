#!/usr/bin/env python3
"""Arma catalogo.xml (formato tipo Google Shopping) leyendo las páginas
públicas de sierraexpres.com.ar. Corre una vez por día en GitHub Actions."""
import html, json, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from xml.sax.saxutils import escape

BASE = "https://sierraexpres.com.ar"
UA = "Mozilla/5.0 (compatible; SierraCatalogo/1.0; +https://github.com/igarciachimeno/sierra-catalogo)"

def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            if i == tries - 1:
                print(f"ERROR {url}: {e}", file=sys.stderr)
                return None
            time.sleep(3 * (i + 1))

def meta(page, prop):
    m = re.search(r'<meta[^>]+property="%s"[^>]+content="([^"]*)"' % re.escape(prop), page)
    return html.unescape(m.group(1)).strip() if m else ""

def product(url):
    page = get(url)
    if not page:
        return None
    title = meta(page, "og:title")
    if not title:
        return None
    price = meta(page, "tiendanube:price")
    stock = meta(page, "tiendanube:stock")
    image = meta(page, "og:image:secure_url") or meta(page, "og:image")
    brand = sku = ""
    cats = []
    for block in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            d = json.loads(block)
        except Exception:
            continue
        t = d.get("@type")
        if t == "Product" and d.get("mainEntityOfPage", {}).get("@id", "").rstrip("/") == url.rstrip("/"):
            brand = (d.get("brand") or {}).get("name", "")
            sku = d.get("sku", "")
        elif t == "WebPage" and "breadcrumb" in d:
            items = d["breadcrumb"].get("itemListElement", [])
            cats = [i.get("name", "") for i in items[1:-1]]
    # Tiendanube: stock "" = ilimitado; "0" = sin stock
    available = "in_stock" if stock != "0" else "out_of_stock"
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    desc = title
    if cats:
        desc += ". Categoría: " + " > ".join(cats)
    if brand:
        desc += ". Marca: " + brand
    return dict(id=slug, title=title, link=url, image=image, price=price,
                available=available, brand=brand, sku=sku, type=" > ".join(cats), desc=desc)

def main():
    sm = get(BASE + "/sitemap.xml")
    urls = sorted(set(u for u in re.findall(r"<loc>(.*?)</loc>", sm)
                      if re.search(r"/productos/[^/]+/?$", u)))
    print(f"{len(urls)} productos en el mapa del sitio")
    with ThreadPoolExecutor(max_workers=4) as ex:
        items = [p for p in ex.map(product, urls) if p]
    print(f"{len(items)} productos leídos")
    if len(items) < 0.8 * len(urls):
        sys.exit("Muy pocos productos leídos: no se publica para no pisar el catálogo bueno.")
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>',
           '<title>Sierra Exprés</title>', f'<link>{BASE}</link>',
           '<description>Catálogo de sierraexpres.com.ar</description>']
    for p in items:
        out.append("<item>")
        out.append(f"<g:id>{escape(p['id'])}</g:id>")
        out.append(f"<title>{escape(p['title'])}</title>")
        out.append(f"<description>{escape(p['desc'])}</description>")
        out.append(f"<link>{escape(p['link'])}</link>")
        if p["image"]:
            out.append(f"<g:image_link>{escape(p['image'])}</g:image_link>")
        if p["price"]:
            out.append(f"<g:price>{p['price']} ARS</g:price>")
        out.append(f"<g:availability>{p['available']}</g:availability>")
        if p["brand"]:
            out.append(f"<g:brand>{escape(p['brand'])}</g:brand>")
        if p["sku"]:
            out.append(f"<g:mpn>{escape(p['sku'])}</g:mpn>")
        if p["type"]:
            out.append(f"<g:product_type>{escape(p['type'])}</g:product_type>")
        out.append("</item>")
    out.append("</channel></rss>")
    with open("catalogo.xml", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")

if __name__ == "__main__":
    main()
