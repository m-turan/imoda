import sys
import urllib.request
import xml.etree.ElementTree as ET
from xml.dom import minidom
from ftplib import FTP, FTP_TLS

DEFAULT_URL = "https://www.imoda.com.tr/xml/dropshipping/MTc1Mw=="

FTP_CONFIG = {
    "host": "ftp.eterella.com",
    "user": "windamdx",
    "password": "c_bJ!-PGMwG57#Hx",
    "secure": False,
    "remoteDir": "/public_html/yasinxml",
}

def read_text(url_or_path: str) -> str:
    if url_or_path.lower().startswith(("http://", "https://")):
        req = urllib.request.Request(
            url_or_path,
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
                "Accept": "*/*"
            }
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", errors="ignore")
    else:
        with open(url_or_path, "r", encoding="utf-8") as f:
            return f.read()

def decimal_fix(s: str) -> str:
    # "389,99" -> "389.99"
    return s.replace(".", "").replace(",", ".") if s else s

def split_category(raw: str):
    # "Giyim >> Elbise" -> ("Giyim", "Elbise", "Elbise", "Giyim >>> Elbise")
    if not raw:
        return "", "", "", ""
    parts = [p.strip() for p in raw.split(">>")]
    parts = [p for p in parts if p]
    main = parts[0] if len(parts) > 0 else ""
    top = parts[1] if len(parts) > 1 else (parts[0] if parts else "")
    sub = parts[2] if len(parts) > 2 else (top or main)
    cat_join = " >>> ".join(parts) if parts else ""
    # En azından main/top/sub dolu olsun
    if not top:
        top = main
    if not sub:
        sub = top
    return main, top, sub, cat_join

def extract_cdata_html_text(elem: ET.Element) -> str:
    # <![CDATA[...]]> içindeki HTML’i olduğu gibi korumaya çalışır (string olarak döner)
    # xml.etree ElementTree yazarken HTML’yi escape edeceği için, son yazımda string replace yapacağız.
    if elem is None:
        return ""
    # elem.text zaten CDATA içeriği (parser CDATA'yı text olarak verir)
    return (elem.text or "").strip()

def convert_product(p: ET.Element, id_text: str):
    # kaynak alanlar
    code = (p.findtext("product_code") or "").strip()
    model = (p.findtext("product_model") or "").strip()
    name = (p.findtext("product_name") or "").strip()
    desc_elem = p.find("product_description")
    desc_html = extract_cdata_html_text(desc_elem)
    category_raw = p.findtext("category") or ""
    link = p.findtext("link") or ""
    images = [img.text.strip() for img in (p.find("images") or []) if (img.text and img.text.strip())]
    price_list_raw = p.findtext("price") or ""
    price_sale_raw = p.findtext("sale_price") or ""
    brand = p.findtext("brand") or ""
    gender = p.findtext("gender") or ""
    shipping_time = p.findtext("shipping_time") or ""
    vat_raw = p.findtext("vat") or ""
    stock_raw = p.findtext("stock") or ""
    currency_raw = (p.findtext("currency") or "").strip().upper()

    # Dönüşümler
    list_price = decimal_fix(price_list_raw)  # listPrice
    price = decimal_fix(price_sale_raw)       # price
    try:
        vat_float = float(vat_raw.replace(",", "."))
    except:
        vat_float = 0.0
    tax = vat_float / 100.0                   # 10 -> 0.1

    currency = "TRY" if currency_raw in ("TL", "TRY", "₺") else currency_raw or "TRY"

    main_cat, top_cat, sub_cat, cat_join = split_category(category_raw.replace("]]>", "").replace("<![CDATA[", "").strip())

    # Variantlar
    variants_el = p.find("varriants") or p.find("variants")
    variant_items = []
    total_qty_from_variants = 0
    if variants_el is not None:
        for v in variants_el.findall("variant"):
            renk = v.attrib.get("Renk", "").strip()
            beden = v.attrib.get("Beden", "").strip()
            qty_raw = v.attrib.get("Stock", "").strip()
            try:
                qty = int(float(qty_raw.replace(",", "."))) if qty_raw else 0
            except:
                qty = 0
            total_qty_from_variants += qty
            variant_items.append({
                "Renk": renk,
                "Beden": beden,
                "quantity": qty,
                "barcode": ""
            })

    # quantity: varsa varyantlardan topla, yoksa <stock>
    if total_qty_from_variants > 0:
        total_quantity = total_qty_from_variants
    else:
        try:
            total_quantity = int(float((stock_raw or "0").replace(",", ".")))
        except:
            total_quantity = 0

    # Çıkış XML’i inşa
    out_prod = ET.Element("product")

    # Boş bırakılacak alanlar da dahil edildi (hedef şemaya uygunluk için)
    ET.SubElement(out_prod, "id").text = id_text
    ET.SubElement(out_prod, "productCode").text = code or model or ""
    ET.SubElement(out_prod, "barcode").text = ""

    ET.SubElement(out_prod, "main_category").text = main_cat
    ET.SubElement(out_prod, "top_category").text = top_cat
    ET.SubElement(out_prod, "sub_category").text = sub_cat
    ET.SubElement(out_prod, "sub_category_").text = ""
    ET.SubElement(out_prod, "categoryID").text = ""
    ET.SubElement(out_prod, "category").text = cat_join
    ET.SubElement(out_prod, "active").text = "1"
    ET.SubElement(out_prod, "brandID").text = "001"
    ET.SubElement(out_prod, "brand").text = brand
    ET.SubElement(out_prod, "name").text = name

    # description: geçici placeholder, sonunda raw HTML ile replace edeceğiz
    desc_el = ET.SubElement(out_prod, "description")
    desc_placeholder = "__DESC_PLACEHOLDER__"
    desc_el.text = desc_placeholder

    variants_out = ET.SubElement(out_prod, "variants")
    for it in variant_items:
        v = ET.SubElement(variants_out, "variant")
        ET.SubElement(v, "name1").text = "Renk"
        ET.SubElement(v, "value1").text = it["Renk"]
        ET.SubElement(v, "name2").text = "Beden"
        ET.SubElement(v, "value2").text = it["Beden"]
        ET.SubElement(v, "quantity").text = str(it["quantity"])
        ET.SubElement(v, "barcode").text = it["barcode"]

    # images -> image1, image2, ...
    for idx, url in enumerate(images[:10], start=1):
        ET.SubElement(out_prod, f"image{idx}").text = url

    # Fiyatlar, vergi, para birimi
    ET.SubElement(out_prod, "listPrice").text = list_price or "0"
    ET.SubElement(out_prod, "price").text = price or list_price or "0"
    ET.SubElement(out_prod, "tax").text = f"{tax:.3g}".rstrip("0").rstrip(".") if tax else "0"
    ET.SubElement(out_prod, "currency").text = currency

    # Diğer alanlar
    ET.SubElement(out_prod, "desi").text = "1"
    ET.SubElement(out_prod, "quantity").text = str(total_quantity)

    # Güzel yazım
    rough = ET.tostring(out_prod, encoding="utf-8")
    parsed = minidom.parseString(rough)
    pretty = parsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")

    # description placeholder’ını raw HTML ile değiştir
    desc_html_stripped = desc_html
    # XML içinde description etiketini bulup replace edelim
    pretty = pretty.replace(
        f"<description>{desc_placeholder}</description>",
        f"<description>{desc_html_stripped}</description>"
    )

    return pretty

def convert_feed(xml_text: str) -> str:
    root = ET.fromstring(xml_text)
    out_root = ET.Element("products")

    # Script etiketlerini kopyala (varsa)
    for tag in root.findall("script"):
        s = ET.SubElement(out_root, "script")
        for k, v in (tag.attrib or {}).items():
            s.set(k, v)

    # Ürünleri dönüştür
    for idx, p in enumerate(root.findall("product"), start=1):
        prod_xml = convert_product(p, f"id{idx}")
        # prod_xml string’ini Element’e çevirip out_root’a ekleyelim
        prod_elem = ET.fromstring(prod_xml)
        out_root.append(prod_elem)

    # Çıkış (pretty print)
    rough = ET.tostring(out_root, encoding="utf-8")
    parsed = minidom.parseString(rough)
    return parsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")

def upload_via_ftp(local_path: str, config: dict, remote_filename: str):
    host = config.get("host")
    user = config.get("user")
    password = config.get("password")
    secure = bool(config.get("secure"))
    remote_dir = config.get("remoteDir", "/")

    conn = FTP_TLS(host) if secure else FTP(host)
    try:
        conn.login(user=user, passwd=password)
        if secure and isinstance(conn, FTP_TLS):
            conn.prot_p()
        # pasif mod çoğu firewall için daha stabil
        conn.set_pasv(True)

        # uzak dizine geç (yoksa derin yaratmayı dene)
        try:
            conn.cwd(remote_dir)
        except Exception:
            # adım adım oluştur
            parts = [p for p in remote_dir.split('/') if p]
            path_so_far = ''
            for part in parts:
                path_so_far += '/' + part
                try:
                    conn.mkd(path_so_far)
                except Exception:
                    pass
            conn.cwd(remote_dir)

        # dosyayı yükle
        with open(local_path, 'rb') as f:
            conn.storbinary(f'STOR {remote_filename}', f)
    finally:
        try:
            conn.quit()
        except Exception:
            pass

def main():
    if len(sys.argv) < 2:
        src = DEFAULT_URL
        dst = "imoda.xml"
    else:
        src = sys.argv[1]
        dst = sys.argv[2] if len(sys.argv) > 2 else "imoda.xml"

    src_xml = read_text(src)
    out_xml = convert_feed(src_xml)

    if dst:
        # Geçici dosya oluştur (FTP için)
        temp_file = f"temp_{dst}"
        with open(temp_file, "w", encoding="utf-8") as f:
            f.write(out_xml)
        
        # FTP'ye yükle
        try:
            upload_via_ftp(temp_file, FTP_CONFIG, dst)
            print(f"FTP yükleme başarılı: {FTP_CONFIG.get('host')}{FTP_CONFIG.get('remoteDir')}/{dst}")
        except Exception as e:
            print(f"FTP yükleme hata: {e}")
        finally:
            # Geçici dosyayı sil
            import os
            try:
                os.remove(temp_file)
            except:
                pass
    else:
        print(out_xml)

if __name__ == "__main__":
    main()
