"""Document-wide selection, independent of follow-up query expansion."""

import re
from collections import defaultdict

_ADMIN = re.compile(
    r"^(?:table of contents|contents|references|bibliography|works cited|cover page|الفهرس|المراجع|(?:جدول|فهرس) المحتويات)$",
    re.I,
)
_KEY = re.compile(
    r"abstract|method|result|discussion|conclusion|خلاصة|منهج|نتائج|استنتاج|ملخص", re.I
)


def is_document_overview_request(query: str) -> bool:
    text = " ".join(query.casefold().split())
    return bool(
        re.search(
            r"(?:اشرح|فهم|وضح)(?:لي| لي)? (?:ال)?(?:ملف|تقرير|مستند|بحث|ورقة| ?pdf)|"
            r"(?:الملف|التقرير|المستند) (?:ده |دا )?(?:عن ايه|بيتكلم عن)|"
            r"(?:explain|summari[sz]e|overview of) (?:the |this |my |these )?(?:document|file|report|paper|pdf)|"
            r"what (?:is|are) (?:this|these) (?:documents?|files?|reports?) about|"
            r"^(?:لخص|لخّص|تلخيص|ملخص|summari[sz]e|summary)\b",
            text,
        )
    )


def _heading(value):
    return re.sub(r"^[\s\d.():#-]+", "", value).strip(" :.-#")


def _sample(rows, count):
    if count >= len(rows):
        return rows
    if count < 2:
        return rows[:count]
    return [rows[round(i * (len(rows) - 1) / (count - 1))] for i in range(count)]


def select_document_overview_chunks(chunks: list[dict], limit: int = 12) -> list[dict]:
    groups = defaultdict(list)
    for row in chunks:
        groups[row.get("document_id")].append(row)
    pools = []
    for rows in groups.values():
        body = []
        for row in rows:
            if (row.get("structure") or {}).get("page_kind") in {
                "cover",
                "front_matter",
                "references",
            }:
                continue
            text = row.get("content", "").strip()
            section = (row.get("structure") or {}).get("section") or ""
            if not any(
                _ADMIN.fullmatch(_heading(x)) for x in (section, text.split("\n", 1)[0])
            ):
                if len(text) >= 100 or (_KEY.search(section) and len(text) >= 20):
                    body.append(row)
        pools.append(body or rows)
    # Distribute the budget fairly, reallocating unused slots to longer files.
    quotas = [0] * len(pools)
    for _ in range(min(limit, sum(map(len, pools)))):
        i = min(
            (j for j, p in enumerate(pools) if quotas[j] < len(p)),
            key=quotas.__getitem__,
        )
        quotas[i] += 1
    selected = []
    for rows, count in zip(pools, quotas):
        by_section = {}
        for i, row in enumerate(rows):
            title = (row.get("structure") or {}).get("section") or ""
            if _KEY.search(title) or re.search(
                r"introduction|background|limitations|recommendations|مقدمة|توصيات",
                title,
                re.I,
            ):
                by_section.setdefault(title.casefold(), i)
        chosen = _sample(list(by_section.values()), count)
        # Prefer broad page coverage before repeating a page.
        seen = {rows[i].get("page_number") for i in chosen}
        candidates = {}
        for i, row in enumerate(rows):
            page = row.get("page_number")
            if page and page not in seen:
                candidates.setdefault(page, i)
        chosen.extend(_sample(list(candidates.values()), count - len(chosen)))
        rest = [i for i in range(len(rows)) if i not in chosen]
        selected.extend(
            rows[i] for i in sorted(chosen + _sample(rest, count - len(chosen)))
        )
    return selected
