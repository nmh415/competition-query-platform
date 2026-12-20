"""Render the searchable directory and a single competition from its own record."""
from datetime import datetime
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from event import ROOT, detail_template
from benefits import REMINDER


def node(parent, tag, text="", **attributes):
    el = ET.SubElement(parent, tag, attributes)
    el.text = text
    return el


def html(page):
    return "<!doctype html>\n" + ET.tostring(page, encoding="unicode", method="html")


def render_home(records, query, desktop=False, email=""):
    page = ET.fromstring((ROOT / "home.html").read_text(encoding="utf-8").split("\n", 1)[1])
    if desktop:
        admin = page.find(".//nav/a[@href='/admin']")
        admin.set("href", "/settings")
        admin.text = "应用设置"
    if email:
        footer = node(page.find("body"), "footer", id="feedback", **{"class": "wrap feedback"})
        node(footer, "span", "问题与修改建议")
        node(footer, "a", email, href="mailto:" + email)
    page.find(".//input").set("value", query)
    page.find(".//span[@class='directory-count']").text = f"共 {len(records)} 场"
    items = page.find(".//div[@id='results']")
    items.remove(items.find("p"))
    if query:
        reset = node(items, "p", **{"class": "lookup-summary"})
        reset.text = f"“{query}”的搜索结果　"
        node(reset, "a", "查看全部", href="/")
    if not records:
        node(items, "p", "没有找到相符的比赛，可以换个名称或简称再试。" if query else "暂时没有公开赛事，已保存的计划和训练仍可查看。", **{"class": "no-results"})
    for record in records:
        link = node(items, "a", href=f"/events/{record['id']}", **{"class": "directory-row " + record["layout"]})
        node(link, "span", record["abbr"] or "赛事", **{"class": "directory-abbr"})
        copy = node(link, "div", **{"class": "directory-copy"})
        line = node(copy, "div", **{"class": "directory-meta"})
        node(line, "span", record["edition"])
        node(line, "span", record["status"], **{"class": "directory-status"})
        node(copy, "h3", record["name"])
        node(copy, "p", record["intro"])
        node(link, "span", "→", **{"class": "directory-arrow", "aria-hidden": "true"})
    return html(page)


def external(parent, link, label=None):
    return node(parent, "a", label or link["name"], href=link["url"], target="_blank", rel="noopener")


def update_timeline(page, dates):
    timeline = page.find(".//ol[@class='timeline']")
    for item in list(timeline):
        timeline.remove(item)
    years = {r["at"][:4] for r in dates if r["at"]}
    timezone = page.find(".//span[@class='time-zone']")
    timezone.text = (next(iter(years)) + " 年 · " if len(years) == 1 and all(r["at"] for r in dates) else "") + "北京时间"
    for row in dates:
        item = node(timeline, "li")
        node(item, "h3", row["label"])
        if row["at"]:
            at = datetime.fromisoformat(row["at"])
            timed = len(row["at"]) > 10
            clock = node(item, "time", datetime=row["at"] + (":00+08:00" if timed else ""))
            node(clock, "b", at.strftime("%m.%d"))
            if len(years) > 1:
                node(clock, "span", str(at.year) + " 年")
            if timed:
                node(clock, "span", at.strftime("%H:%M"))
        else:
            node(item, "span", "待公布", **{"class": "time-pending"})
        node(item, "p", row["note"])
    if not dates:
        node(page.find(".//section[@id='dates']"), "p", "赛程待公布。")


def render_benefits(section, text):
    # Keep the editor free-form: custom paragraphs work even without template headings.
    section.remove(section.find("p[@data-field='benefits']"))
    if not text.strip():
        node(section, "p", "赛事等级、保研加分和综测学习竞赛奖励分待补充。")
        return
    target = section
    columns = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line in ("保研加分", "综测学习竞赛奖励分"):
            if columns is None:
                columns = node(section, "div", **{"class": "score-columns"})
            target = node(columns, "div")
            node(target, "h3", line)
        elif line == "计分说明":
            target = node(section, "details", **{"class": "score-notes"})
            node(target, "summary", "查看名次折算和累计规则")
        else:
            node(target, "p", line)


def render_student(data, email=""):
    page = detail_template()
    main = page.find("body/main")
    main.remove(main.find("p[@id='offline-note']"))
    page.find(".//form[@id='ask-form']").set("action", f"/api/events/{data['id']}/ask")
    page.find(".//footer/span/span").tail = " " + data["edition"]
    cover = page.find(".//section[@class='cover']")
    page.find("head/title").text = f"{data['name']} · {data['edition']} · 大学生智能选赛与备赛助手"
    page.find("head/meta[@name='description']").set("content", data["intro"])
    title = cover.find(".//h1")
    title.clear()
    title.set("id", "event-title")
    if data["name"].startswith("全国大学生"):
        title.text = "全国大学生"
        node(title, "br").tail = data["name"][5:]
    elif "大学生" in data["name"]:
        prefix, term, subject = data["name"].partition("大学生")
        title.text = prefix + term
        node(title, "span", subject, **{"class": "title-subject"})
    else:
        title.text = data["name"]
    # Keep the edition visible even when the cover has scrolled out of view.
    page.find(".//div[@class='ask-intro']/p").text = f"{data['edition']} · {data['status']}"
    edition = cover.find(".//div[@class='edition']")
    edition.clear()
    edition.set("class", "edition")
    node(edition, "span", data["status"], **{"class":"archive"})
    node(edition, "span", data["edition"] + (" / " + data["abbr"] if data["abbr"] else ""))
    update_timeline(page, data["dates"])
    guide = page.find(".//section[@id='guide']")
    modeling = data["layout"] == "modeling"
    if not modeling:
        fig = cover.find("figure")
        fig.clear()
        fig.set("class", "math-figure")
        if data["layout"] == "exam":
            diagram = node(fig, "div", **{"class":"unit-plot","aria-hidden":"true"})
            node(diagram,"i")
            node(fig,"figcaption","单位圆　x² + y² = 1")
        else:
            page.find(".//textarea[@id='ask-input']").set("placeholder", "例如：我适合哪个组别？需要提前准备什么？")
            cover.remove(fig)
            cover.set("class", "cover cover-simple")
        for el in list(guide)[1:]:
            guide.remove(el)
        for heading, key in (("比赛怎么进行？","task"), ("谁可以参加，怎么选组？","audience")):
            node(guide,"h3",heading)
            node(guide,"p", data[key] or "待补充")
    benefits = page.find(".//section[@id='benefits']")
    render_benefits(benefits, data["benefits"])
    for el in page.findall(".//*[@data-field]"):
        key = el.get("data-field")
        if key == "registration" and not data[key].strip():
            el.text = "报名办法待补充。请查看本届赛事的官方通知，确认报名入口、所需材料和截止时间。"
        else:
            el.text = data[key] or "待补充"
    facts = page.find(".//section[@class='facts']/dl")
    for row, (label,key) in zip(facts, [("主办单位","organizer"), ("组队人数" if modeling else "参赛形式","format"), ("竞赛组别","groups")]):
        row.find("dt").text = label
        row.find("dd").text = data[key] or "待补充"
    by_role = {s["role"]:s for s in data["official"] if s["role"]}
    for parent in page.iter():
        for link in parent.findall("a[@data-source]"):
            source = by_role.get(link.get("data-source"))
            if not modeling and link.get("data-source") == "notice":
                source = next(iter(data["official"]), None)
                link.text = "赛事通知 "
            if source:
                if data["layout"] == "general" and link.get("data-source") == "schedule":
                    link.text = source["name"] + " "
                link.set("href", source["url"])
            elif parent.tag == "small":
                parent.remove(link)
                parent.text = "这是帮助理解建模的教学示例。"
            else:
                parent.remove(link)
    sources = page.find(".//section[@id='sources']")
    for link in sources.findall("a"):
        sources.remove(link)
    for source in data["official"]:
        link = external(sources, source)
        link.text = None
        name = node(link,"span",source["name"])
        if urlsplit(source["url"]).path.lower().endswith(".pdf"):
            name.text += " "
            node(name,"small","PDF")
        node(link,"span","↗", **{"aria-hidden":"true"})
    if not data["official"]:
        node(sources,"p","待补充")
    if data["school"]:
        links = node(benefits, "ul", **{"class": "school-links"})
        for source in data["school"]:
            external(node(links,"li"),source)
    note = node(benefits, "p", REMINDER, **{"class": "score-disclaimer"})
    if email:
        note.text += "如有疑问或修改建议，请通过"
        node(note, "a", "首页邮箱", href="/#feedback").tail = "联系我。"
    return html(page)
