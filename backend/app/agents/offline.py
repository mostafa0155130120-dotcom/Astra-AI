"""Show computed values or original passages when generation is unavailable."""

import re


def local_evidence(context, calculations, language, *, overview=False):
    ar = language == "Arabic"

    def literal(text):
        # File contents are untrusted. Keep Markdown links and HTML inert.
        return "\n".join("    " + line for line in text.splitlines())

    if calculations:
        heading = (
            "دي الحسابات المباشرة من الملف من غير نموذج توليد."
            if ar
            else "Computed directly from your data without a language model."
        )
        return (
            heading
            + "\n\n"
            + literal(calculations[:8000])
            + ("\n\n…" if len(calculations) > 8000 else "")
        )
    if not context:
        return ""
    passages = []
    for part in re.split(r"\n\n(?=\[Source: )", context):
        header, _, body = part.partition("\n")
        body = (
            body.split("\n[Parent context]")[0]
            .removeprefix("[Matched passage]\n")
            .strip()
        )
        if body:
            passages.append(
                literal(header + "\n" + body[:500] + ("…" if len(body) > 500 else ""))
            )
    if not passages:
        return ""
    if overview:
        heading = (
            "النموذج مش متاح حاليًا. دي مقتطفات من أجزاء مختلفة من الملف."
            if ar
            else "Generation is unavailable. Here are excerpts from across the document."
        )
    else:
        heading = (
            "النموذج مش متاح حاليًا. دي أقرب مقتطفات للسؤال، وممكن ما يكونش فيها الإجابة."
            if ar
            else "Generation is unavailable. These passages may be relevant but may not contain the answer."
        )
    return heading + "\n\n" + "\n\n".join(passages[: 12 if overview else 3])
