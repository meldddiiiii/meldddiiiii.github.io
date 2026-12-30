#!/usr/bin/env python3
"""Fill the resume-driven parts of index.html from Mel's Overleaf resume (.tex).

Usage: python3 update_from_resume.py path/to/resume.tex path/to/index.html

Only text between these marker pairs in index.html is replaced:
  <!-- resume:skills -->   ... <!-- /resume:skills -->    Town Hall toolbox
  <!-- resume:work -->     ... <!-- /resume:work -->      Lab experience
  <!-- resume:extra -->    ... <!-- /resume:extra -->     Launch Pad teams
  <!-- resume:projects --> ... <!-- /resume:projects -->  Workshop projects
Everything else on the site (case files, dialogue, theatre, map) is hand-written.
"""
import datetime
import html
import re
import sys

# Lab/team entries whose org name contains a key get links to these case files.
CASE_LINKS = {
    "Penceive": [("reflow", "03"), ("soak", "04")],
    "Nanofabrication": [("pecvd", "01"), ("litho", "02")],
    "Advanced Spacecraft": [("pcb", "05")],
    "Tap Desk": [("tapdesk", "06")],
}
MONTHS = {m: m[:3] for m in ["January", "February", "March", "April", "May", "June", "July",
                             "August", "September", "October", "November", "December"]}
SUB = str.maketrans("0123456789+-", "₀₁₂₃₄₅₆₇₈₉₊₋")
SUP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")
MATH = {r"\pm": "±", r"\times": "×", r"\mu": "µ", r"\Omega": "Ω", r"\sim": "~",
        r"\approx": "≈", r"\geq": "≥", r"\leq": "≤", r"\rightarrow": "→", r"\to": "→",
        r"\degree": "°", r"\circ": "°", "|": "|"}


def read_arg(s, i):
    """Return (content, index after) of the {...} group starting at or after i."""
    while s[i].isspace():
        i += 1
    if s[i] != "{":
        raise ValueError("expected { at: " + s[i:i + 40])
    depth, j = 0, i
    while True:
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1


def read_args(s, i, n):
    out = []
    for _ in range(n):
        a, i = read_arg(s, i)
        out.append(a)
    return out, i


def math_to_text(m):
    m = m.strip()
    for k, v in MATH.items():
        m = m.replace(k, v)
    m = re.sub(r"_\{([^}]*)\}|_(\w)", lambda g: (g.group(1) or g.group(2)).translate(SUB), m)
    m = re.sub(r"\^\{([^}]*)\}|\^(\w)", lambda g: (g.group(1) or g.group(2)).translate(SUP), m)
    return m.replace("{", "").replace("}", "")


def tex(s):
    """LaTeX snippet -> plain text."""
    s = re.sub(r"\$(.*?)\$", lambda g: math_to_text(g.group(1)), s)
    s = re.sub(r"\\textasciitilde(\{\})?\s*", "~", s)
    s = re.sub(r"\\href\{[^}]*\}", "", s)
    for a, b in [(r"\%", "%"), (r"\$", "$"), (r"\&", "&"), (r"\#", "#"), (r"\_", "_"),
                 ("---", "—"), ("--", "–"), ("``", "\u201c"), ("''", "\u201d"), ("\\\\", " ")]:
        s = s.replace(a, b)
    s = re.sub(r"\\(textbf|textit|emph|text|textsc|underline|small|footnotesize|large)\b\s*", "", s)
    s = re.sub(r"\\[a-zA-Z]+\*?\s*", "", s)
    s = s.replace("{", "").replace("}", "").replace("~", "~")
    return re.sub(r"\s+", " ", s).strip()


def nice_date(d):
    d = tex(d)
    for full, short in MONTHS.items():
        d = d.replace(full, short)
    return d.replace("Present", "now").replace(" – ", " to ").replace("–", " to ")


def parse(path):
    src = open(path, encoding="utf-8").read()
    src = re.sub(r"(?<!\\)%.*", "", src)
    body = src.split(r"\begin{document}", 1)[1].split(r"\end{document}", 1)[0]
    parts = re.split(r"\\section\*?\{([^}]*)\}", body)
    sections = {}
    for name, content in zip(parts[1::2], parts[2::2]):
        sections[tex(name).lower()] = content

    def entries(content):
        out = []
        pat = re.compile(r"\\(resumeSubheading|resumeProjectHeading|resumeItem|resumeDesc)(?![A-Za-z])")
        i = 0
        while True:
            m = pat.search(content, i)
            if not m:
                return out
            kind = m.group(1)
            if kind == "resumeSubheading":
                a, i = read_args(content, m.end(), 4)
                out.append({"org": a[0], "where": a[1], "title": a[2], "dates": a[3], "items": []})
            elif kind == "resumeProjectHeading":
                a, i = read_args(content, m.end(), 2)
                bold = re.search(r"\\textbf\{", a[0])
                if bold:
                    name, after = read_arg(a[0], bold.end() - 1)
                    rest = a[0][after:]
                else:
                    name, rest = a[0], ""
                out.append({"org": name, "where": "", "title": rest.strip(" ()"), "dates": a[1], "items": []})
            else:
                (a,), i = read_args(content, m.end(), 1)
                if out:
                    out[-1]["items"].append(a)

    def find(*keys):
        for k, v in sections.items():
            if any(key in k for key in keys):
                return v
        return ""

    skills = []
    sk = find("skill")
    for m in re.finditer(r"\\textbf\{", sk):
        label, j = read_arg(sk, m.end() - 1)
        try:
            value, _ = read_arg(sk, j)
        except (ValueError, IndexError):
            continue
        skills.append((tex(label), tex(value).lstrip(": ").strip()))

    return {
        "work": entries(find("experience", "work")),
        "extra": entries(find("extracurricular", "activities", "leadership")),
        "projects": entries(find("project")),
        "skills": skills,
    }


def split_top(s):
    out, depth, cur = [], 0, ""
    for c in s:
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        if c in ",;" and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
    if cur.strip():
        out.append(cur.strip())
    return out


e = lambda s: html.escape(s, quote=False)


def bullets(items):
    if not items:
        return ""
    return '<ul class="bul">' + "".join(f"<li>{e(tex(x))}</li>" for x in items) + "</ul>"


def case_links(org):
    for key, links in CASE_LINKS.items():
        if key in org:
            a = [f'<a href="#{h}">case file {n}</a>' for h, n in links]
            return '<p class="see">See ' + " and ".join(a) + ".</p>"
    return ""


def render(data, today):
    out = {}
    lines = [f'      <p class="synced">Synced from my resume · {today}</p>', '      <ul class="log">']
    for x in data["work"]:
        lines.append(f'        <li><span class="meta">{e(nice_date(x["dates"]))}</span><div>'
                     f'<h3>{e(tex(x["title"]))}</h3><span class="meta">{e(tex(x["org"]))}</span>'
                     f'{bullets(x["items"])}{case_links(tex(x["org"]))}</div></li>')
    lines.append("      </ul>")
    out["work"] = "\n".join(lines)

    lines = ['      <div class="teams">']
    for x in data["extra"]:
        lines.append(f'        <div class="team"><h3>{e(tex(x["org"]))}</h3>'
                     f'<span class="meta">{e(tex(x["title"]))} · {e(nice_date(x["dates"]))}</span>'
                     f'{bullets(x["items"])}{case_links(tex(x["org"]))}</div>')
    lines.append("      </div>")
    out["extra"] = "\n".join(lines)

    icon = ('<svg viewBox="0 0 44 44" aria-hidden="true"><rect x="10" y="10" width="24" height="24" rx="3" '
            'fill="var(--sun)" stroke="var(--ink)" stroke-width="2.5"/><path d="M16 10V4M22 10V4M28 10V4'
            'M16 40v-6M22 40v-6M28 40v-6M10 16H4M10 22H4M10 28H4M40 16h-6M40 22h-6M40 28h-6" '
            'stroke="var(--ink)" stroke-width="2.5"/></svg>')
    lines = []
    for x in data["projects"]:
        active = "Present" in x["dates"]
        label = '<span class="quest">Active quest</span>' if active else '<span class="quest done">Completed</span>'
        sub = tex(x["title"])
        lines.append(f'        <li>{icon}\n          {label}<h3>{e(tex(x["org"]))}</h3>'
                     + (f'<span class="meta">{e(sub)} · {e(nice_date(x["dates"]))}</span>' if sub else
                        f'<span class="meta">{e(nice_date(x["dates"]))}</span>')
                     + "".join(f"<p>{e(tex(i))}</p>" for i in x["items"]) + case_links(tex(x["org"])) + "</li>")
    out["projects"] = "\n".join(lines)

    lines = ['        <div class="tgrid">']
    for label, value in data["skills"]:
        lines.append(f"          <div><h4>{e(label)}</h4><ul>"
                     + "".join(f"<li>{e(v[:1].upper() + v[1:])}</li>" for v in split_top(value)) + "</ul></div>")
    lines.append("        </div>")
    out["skills"] = "\n".join(lines)
    return out


def main(tex_path, html_path):
    data = parse(tex_path)
    if not data["work"]:
        sys.exit("No Work Experience entries found in the resume; leaving the site unchanged.")
    today = datetime.date.today().strftime("%b %-d, %Y")
    blocks = render(data, today)
    page = open(html_path, encoding="utf-8").read()
    for name, content in blocks.items():
        pat = re.compile(rf"([ \t]*)(<!-- resume:{name} -->).*?(<!-- /resume:{name} -->)", re.S)
        if not pat.search(page):
            sys.exit(f"Marker <!-- resume:{name} --> missing in {html_path}")
        page = pat.sub(lambda m: m.group(1) + m.group(2) + "\n" + content + "\n" + m.group(1) + m.group(3), page)
    open(html_path, "w", encoding="utf-8").write(page)
    print(f"Updated {html_path}: {len(data['work'])} jobs, {len(data['extra'])} teams, "
          f"{len(data['projects'])} projects, {len(data['skills'])} skill groups")


if __name__ == "__main__":
    main(*sys.argv[1:3])
