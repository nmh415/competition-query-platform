"""Interest areas, shared skill scale and editable preparation suggestions."""

LEVELS = ["暂未接触", "了解基础", "比较熟练", "有实践经验"]
EXPLORE = "暂无明确方向，希望 AI 推荐"
DOMAINS = {
    "数学与建模": ["数学基础", "编程能力", "数据分析"],
    "计算机与人工智能": ["编程能力", "算法基础", "项目经验"],
    "机械与工程设计": ["CAD 绘图", "三维建模", "动手能力"],
    "创新创业": ["商业分析", "团队协作", "路演能力"],
    "英语与语言表达": ["英语基础", "写作能力", "口语能力"],
    "经济与商业管理": ["经济学基础", "商业分析", "数据分析"],
    "艺术与创意设计": ["审美能力", "绘画基础", "设计软件使用能力"],
    "科学研究与实验": ["实验设计", "动手能力", "数据分析"],
}

# Used only on first initialization. These suggestions do not change eligibility.
EXAMPLES = {
    "modeling": {
        "directions": ["数学与建模"], "majors": "数学、计算机、工科、经管等，可跨专业合作", "hours": 8,
        "skills": [{"name": "数学基础", "level": "了解基础"}, {"name": "编程能力", "level": "了解基础"},
                   {"name": "数据分析", "level": "比较熟练"}, {"name": "论文写作", "level": "了解基础"}],
    },
    "exam": {
        "directions": ["数学与建模"], "majors": "数学类及学习高等数学的非数学类专业，按专业选组", "hours": 4,
        "skills": [{"name": "数学基础", "level": "比较熟练"}, {"name": "逻辑推理", "level": "了解基础"}],
    },
}


def domain_map(events):
    result = {name: skills.copy() for name, skills in DOMAINS.items()}
    for event in events:
        req = event["requirements"]
        for area in req["directions"]:
            skills = result.setdefault(area, [])
            for skill in req["skills"]:
                if skill["name"] not in skills:
                    skills.append(skill["name"])
    return result
