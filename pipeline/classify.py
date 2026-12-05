"""Keyword rules for region/theme tags and master-fund grouping. Correct mistakes in config/overrides.json."""
import re

REGIONS = [
    ("Vietnam", r"vietnam|เวียดนาม"), ("India", r"india|อินเดีย"), ("China", r"china|chinese|a-shares?|hang seng|จีน"),
    ("Japan", r"japan|topix|nikkei|ญี่ปุ่น"), ("Korea", r"korea|เกาหลี"), ("Taiwan", r"taiwan|ไต้หวัน"),
    ("Indonesia", r"indonesia|อินโดนีเซีย"), ("Latin America", r"latin america|brazil|ละตินอเมริกา"),
    ("United States", r"usa?\b|u\.s\.|america|s&p ?500|nasdaq|สหรัฐ|อเมริกา"), ("Europe", r"europe|euro\b|ยุโรป"),
    ("ASEAN", r"asean|อาเซียน"), ("Emerging Markets", r"emerging|ตลาดเกิดใหม่"), ("Asia", r"asia|pacific|เอเชีย"),
    ("Global", r"global|world|acwi|international|โกลบอล|ทั่วโลก"), ("Thailand", r"thai|set ?50|set ?100|ไทย"),
]
THEMES = [
    ("Gold", r"gold\b|ทองคำ"), ("Oil", r"\boil\b|น้ำมัน"), ("Semiconductor", r"semiconductor|เซมิคอน"),
    ("AI & Robotics", r"artificial intelligence|\bai\b|robot"), ("Cybersecurity", r"cyber"),
    ("Technology", r"tech|digital|internet|cloud|nasdaq|เทคโนโลยี|ดิจิทัล"), ("Innovation", r"innovat|disrupt"),
    ("Health Care", r"health|biotech|pharma|medical|genomic|เฮลท์|สุขภาพ"),
    ("Clean Energy & Climate", r"clean energy|climate|renewable|energy transition|พลังงานสะอาด"),
    ("Energy", r"energy|พลังงาน"), ("Infrastructure", r"infra|โครงสร้างพื้นฐาน"),
    ("Property & REIT", r"propert|reit|real estate|อสังหา"), ("Financials", r"financial|bank|การเงิน|ธนาคาร"),
    ("Consumer", r"consumer|luxury|brand|ผู้บริโภค"), ("Private Assets", r"private (equity|credit|asset|market)|\bpe\b"),
    ("ESG", r"\besg\b|sustainab|ยั่งยืน"), ("Dividend", r"dividend|ปันผล"), ("Small & Mid Cap", r"small|mid[- ]?cap"),
]
_R = [(n, re.compile(r"(?<![a-z])(?:%s)" % p)) for n, p in REGIONS]
_T = [(n, re.compile(r"(?<![a-z])(?:%s)" % p)) for n, p in THEMES]


def tags(*names):
    text = " ".join(n or "" for n in names).lower().replace("_", " ")
    # Thai has no spaces between words, so Thai patterns must not require a boundary
    thai = "".join(ch for ch in text if "฀" <= ch <= "๿" or ch == " ")
    def hits(rules):
        return [n for n, rx in rules if rx.search(text) or any(
            part in thai for part in rx.pattern[len("(?<![a-z])(?:"):-1].split("|") if not part.isascii())]
    return hits(_R)[:2], hits(_T)[:3]


_NOISE = set("fund funds the class share shares acc accumulation dist distributing inc usd eur gbp jpy sgd hkd "
             "plc sicav icav ucits i a b c d s x z j h hedged".split())


def master_key(name):
    s = (name or "").replace("กองทุนรวม", " ").replace("กองทุน", " ").lower()
    for long, short in (("j.p. morgan", "jpmorgan"), ("jp morgan", "jpmorgan"), ("jpmorgan funds", "jpmorgan"),
                        ("global investors series", "gis"), ("blackrock global funds", "bgf"),
                        ("schroder international selection fund", "schroder isf")):
        s = s.replace(long, short)
    s = re.split(r"\b(?:share class|class)\b", s.replace("s&p", "sp"))[0]
    s = re.sub(r"\([^)]*\)|[®™©]", " ", s)
    words = [w for w in re.sub(r"[^a-z0-9฀-๿]+", " ", s).split() if w not in _NOISE]
    return " ".join(words)
