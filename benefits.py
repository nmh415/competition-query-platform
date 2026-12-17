"""Reference text for the WHUT recommendation and comprehensive assessment rubrics."""
import re

# 推免细则第二部分（一）。每一行按获奖者署名顺序列第 1 至第 8 名的智育奖励分。
NATIONAL = {
    "A1": {
        "特等奖": (10, 10, 10, 8, 7, 6, 5, 4),
        "一等奖或金奖": (10, 10, 10, 7, 6, 5, 4, 3),
        "二等奖或银奖": (9, 9, 7, 6, 5, 4, 3, 2),
        "三等奖或铜奖": (7, 7, 5, 4, 3, 2.5, 2, 1.5),
    },
    "A2": {
        "特等奖或一等奖": (7, 7, 7, 5, 4, 3.5, 3, 2.5),
        "二等奖": (6, 6, 5, 4, 3, 2.5, 2, 1.5),
        "三等奖": (5, 5, 4, 3, 2, 1.5, 1, 0.8),
    },
    "A3": {
        "特等奖或一等奖": (5, 5, 5, 3.5, 3, 2.5, 2, 1.5),
        "二等奖": (4, 4, 3, 2.5, 2, 1.5, 1, 0.8),
        "三等奖": (3, 3, 2, 1.5, 1.2, 1, 0.8, 0.5),
    },
}
PROVINCIAL_AND_B = {
    "特等奖或一等奖": (3, 2.5, 2, 1.5, 1.2, 1, 0.5, 0.5),
    "二等奖": (2, 1.5, 1.2, 1, 1, 0.5, 0.5, 0.25),
    "三等奖": (1.5, 1, 0.8, 0.5, 0.5, 0.25, 0.25, 0.25),
}
# 《创新实践奖励量表》附件 3 第一项，顺序为一、二、三等奖。
ASSESSMENT = {
    "国家级": (3, 2.5, 2), "省级": (2, 1.5, 1), "校级": (1, 0.8, 0.6),
    "院级": (0.5, 0.4, 0.3), "年级": (0.3, 0.2, 0.1),
}
REMINDER = "以上内容仅供参考，请以学校和学院最新政策为准。"


def rank_text(values):
    if len(values) == 1:
        return f"加 {values[0]} 分"
    if len(values) == 3 and values[0] == values[1] != values[2]:
        return f"前 2 名各加 {values[0]} 分，第 3 名加 {values[2]} 分"
    if len(set(values)) == 1:
        return f"前 {len(values)} 名各加 {values[0]} 分"
    return f"第 1 至第 {len(values)} 名依次加 " + "、".join(map(str, values)) + " 分"


def make_benefits(grade, members, *, layout="general"):
    if grade not in (*NATIONAL, "B1", "B2") or type(members) is not int or not 1 <= members <= 8:
        raise ValueError("请核对赛事等级和获奖人数（1 至 8 人）。")
    lines = [f"该竞赛为 {grade} 类竞赛。", "保研加分"]
    if layout == "modeling":
        lines.append("加分看校内认定的队员排名。全国获奖名单中的队员顺序不代表排名。")
    elif layout == "exam":
        lines.append("初赛和决赛分别评奖，同一届只计最高分。")
    elif members > 1:
        lines.append("按团队成员排名计分。")
    if grade in NATIONAL:
        groups = [("国家级", NATIONAL[grade]), ("省级", PROVINCIAL_AND_B)]
    else:
        groups = [("", PROVINCIAL_AND_B)]
    for level, scores in groups:
        for award, values in scores.items():
            # 2026 建模全国奖仅设一、二等奖。两场示例均不单列特等奖。
            if layout == "modeling" and level == "国家级" and award == "三等奖":
                continue
            if layout in ("modeling", "exam"):
                award = award.removeprefix("特等奖或")
            separator = "，" if members > 1 else ""
            lines.append(f"{level}{award}{separator}{rank_text(values[:members])}。")
    lines.extend(["综测学习竞赛奖励分", "以下分值依次对应一等奖、二等奖、三等奖。"])
    for level, values in ASSESSMENT.items():
        lines.append(level + "分别加 " + "、".join(map(str, values)) + " 分。")
    lines.append("计分说明")
    if layout == "exam":
        lines.append("推免智育奖励分累计不超过 10 分。")
    else:
        lines.append("推免时，同一竞赛只取最高分。智育奖励分累计不超过 10 分。")
    lines.append("综测按比赛名次折算时，第 1、2 名按一等奖，第 3、4 名按二等奖，第 5 至 8 名按三等奖。")
    if layout == "general":
        lines.append("设特等奖时，特等奖按一等奖计，其他奖项依次顺延。")
    lines.append("综测中，同一项目在不同级别获奖只取最高分，不同项目可以累计。")
    return "\n".join(lines)


def example_benefits(layout):
    # 武汉理工 2024 版认定目录第 5、118 项；分数与原计算机与人工智能学院 2027 届公示核对。
    grade, members = {"modeling": ("A2", 3), "exam": ("B2", 1)}[layout]
    return make_benefits(grade, members, layout=layout)


def contact_email(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='site_contact'").fetchone():
        return ""
    row = db.execute("SELECT email FROM site_contact WHERE id=1").fetchone()
    return row[0] if row else ""


def save_contact(db, email):
    if not isinstance(email, str) or len(email) > 254 or (email and not re.fullmatch(
            r"[a-zA-Z0-9._+%-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+", email)):
        raise ValueError("请填写有效的反馈邮箱，或留空。")
    db.execute("CREATE TABLE IF NOT EXISTS site_contact (id INTEGER PRIMARY KEY CHECK (id=1), email TEXT NOT NULL)")
    db.execute("INSERT OR REPLACE INTO site_contact VALUES (1, ?)", (email,))
