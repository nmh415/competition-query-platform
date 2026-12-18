"""第三轮赛事初始资料。只在目录升级时写入，之后由管理员维护。"""
from benefits import make_benefits


def milestone(label, at, note):
    return dict(label=label, at=at, note=note)


def link(name, url, role=""):
    return dict(name=name, url=url, role=role)


def requirements(area, majors, hours, **skills):
    return dict(directions=[area], majors=majors, hours=hours,
                skills=[dict(name=name, level=level) for name, level in skills.items()])


SCORE_URL = "https://ai.whut.edu.cn/bksjy/tzgg/202609/t20260911_1417180.shtml"
SCORE_LABEL = "往届计分明细"


def score_heading(grade):
    return f"{grade} 类个人赛 · 往届参考"


def personal_scores(grade):
    rubric = make_benefits(grade, 1).split("\n", 1)[1]
    return f"{score_heading(grade)}\n{rubric}"


def update_personal_scores(db):
    """Remove only the original sample sentences. Keep edited rules and links."""
    old_title = "武汉理工大学 · 计算机与人工智能学院 2027 届推免公示（含计分明细）"
    examples = {
        "LQB": ("A3", "软件赛省级三等奖计 1.5 分。"),
        "NECCS": ("B1", "一、二、三等奖分别计 3、2、1.5 分。"),
    }
    for abbr, (grade, example) in examples.items():
        old = f"武理工往届参考 · {grade} 类个人赛。计算机与人工智能学院 2027 届推免公示中，{example}"
        for eid, body in db.execute("SELECT id,benefits FROM competitions WHERE abbr=?", (abbr,)):
            header, newline, rules = body.partition("\n")
            change = db.execute("""UPDATE resources SET name=? WHERE event_id=? AND kind='school'
                                   AND url=? AND name=?""", (SCORE_LABEL, eid, SCORE_URL, old_title))
            if header == old:
                body = score_heading(grade) + newline + rules
            if header == old or change.rowcount:
                db.execute("UPDATE competitions SET benefits=?,revision=revision+1 WHERE id=?", (body, eid))


def entries():
    whut = link(SCORE_LABEL, SCORE_URL)
    common = dict(school_signup="待补充", school_award="待补充", school=[whut])
    yield dict(
        **common, name="蓝桥杯全国大学生软件和信息技术大赛", abbr="LQB",
        edition="第十八届 · 2027 软件赛", status="软件赛报名中",
        intro="选一门编程语言，独立在电脑上解题，提交能通过测试的程序。",
        organizer="蓝桥杯全国大学生软件和信息技术大赛组委会",
        format="个人上机（程序设计）", groups="研究生组、大学 A / B / C 组",
        task=("这里介绍软件赛的程序设计类。你可以选 C/C++、Java 或 Python。例如，给你几百条借车记录，找出借车最多的时段。你需要读懂输入格式，写程序算出结果，检查边界情况，再按题目要求提交答案或代码。\n"
              "省赛限时 4 小时。获得省赛一等奖可晋级全国总决赛。Web 应用开发、软件测试、电子赛和设计类赛项另有规则。视觉艺术设计赛、数字科技创新赛的报名和作品提交截至 2027 年 4 月 26 日 14:00。"),
        audience=("报名时在读的全日制研究生、本科生和高职高专学生可参加。适合学过一门语言、想练习算法和调试的同学，专业不限。\n"
                  "研究生选研究生组。武汉理工大学本科生参加上述三项程序设计选大学 A 组。其他院校按办学层次和组别要求选 A、B 或 C 组，别按自认为的难度选组。"),
        registration=("先看本校是否组织选拔或统一报名。进入蓝桥杯大赛官网，注册并核对学籍，选第十八届软件赛、语言和组别，按学校安排完成审核、缴费并确认报名状态。学校收名单的时间可能早于全国截止时间。赛前一周登录报名系统打印准考证。"),
        dates=[
            milestone("软件赛开放报名", "2026-10-08T10:00", "先确认学校报名方式和参赛组别。"),
            milestone("软件赛全国报名截止", "2026-12-18T14:00", "适用于本页介绍的程序设计赛项。"),
            milestone("程序设计省赛（拟）", "2027-04-10T09:00", "至 13:00。软件测试等赛项另排在 4 月 24 日。"),
            milestone("全国总决赛（拟）", "2027-06-12", "程序设计类入围选手参加。具体时间和地点见准考证。"),
        ],
        official=[
            link("第十八届蓝桥杯大赛通知", "https://dasai.lanqiao.cn/notices/3002/", "notice"),
            link("组委会 · 省赛和总决赛时间安排", "https://tuanwei.hbu.edu.cn/upload/files/2026/10/d12642afdc02570d.pdf", "schedule"),
            link("蓝桥杯官网 · 报名指南", "https://dasai.lanqiao.cn/notices/3292/"),
            link("中国石油大学（北京）克拉玛依校区 · 大赛通知及附件", "https://www.cupk.edu.cn/szxy/c/2026-11-16/539755.shtml"),
            link("云南大学教务处 · 程序设计组别说明", "https://jwc.ynu.edu.cn/info/1009/4415.htm"),
        ],
        benefits=personal_scores("A3"),
        requirements=requirements("计算机与人工智能", "计算机、软件工程、电子信息及其他喜欢编程的专业", 6,
                                  编程能力="比较熟练", 算法基础="了解基础", 代码调试="了解基础"),
    )
    yield dict(
        **common, name="全国大学生英语竞赛", abbr="NECCS",
        edition="第 29 届 · 2027", status="全国平台报名中",
        intro="个人参加英语笔试，练听力、阅读、翻译和写作，按学段和专业选类别。",
        organizer="全国高等师范院校外语教学与研究协作组", format="个人笔试（含听力）", groups="A、B、C、D 四类",
        task=("初赛和决赛的笔试各 120 分钟，满分 150 分，其中听力占 30 分。除了听录音、读文章，还要做词汇、翻译和写作等题。可以先找一套本类别样题，计时做完，再看最费时间的是哪部分。\n"
              "初赛评出二、三等奖，并选拔决赛选手。决赛评出特等奖和一等奖，是否加试口语看赛区安排。暑期全国总决赛另行组织。"),
        audience=("适合希望提高英语综合应用能力的在校学生。A 类面向研究生，B 类面向英语专业本、专科生，C 类面向非英语专业普通本科生，D 类面向体育类、艺术类本科生和非英语专业高职高专生。\n"
                  "例如，英语专业本科生报 B 类，软件工程本科生报 C 类，艺术设计本科生报 D 类。只能按身份报一个类别。"),
        registration=("先查本校外国语学院或教务处通知。如果学校开放线上报名，在全国平台选本校所在赛区和学校，核对类别、学号和联系方式，缴费后确认报名成功，考前按学校通知领取或打印准考证。学校统一收名单的，走校内渠道。不能跨校报名或直接向组委会单独报名。"),
        dates=[
            milestone("全国平台开放", "2026-12-15T00:00", "各校开通时间不同，先查本校通知。"),
            milestone("全国平台报名截止", "2027-03-15T23:59", "学校可能提前截止。"),
            milestone("全国初赛", "2027-04-18T09:00", "笔试至 11:00，含听力。"),
            milestone("全国决赛", "2027-05-16T09:00", "笔试至 11:00，入围后按赛区安排参加。"),
        ],
        official=[
            link("全国大学生英语竞赛组委会 · 2027 年竞赛通知与报名", "https://www.saikr.com/neccs/2027", "notice"),
            link("组委会 · 全国平台报名时间及赛程（手机版）", "https://m.saikr.com/neccs/2027", "schedule"),
            link("南京农业大学外国语学院 · 全国竞赛类别、题型和评奖说明", "https://foreign.njau.edu.cn/info/1053/7158.htm"),
            link("全国大学生英语竞赛官网 · 样题与通知", "https://www.chinaneccs.cn/"),
        ],
        benefits=personal_scores("B1"),
        requirements=requirements("英语与语言表达", "英语、翻译及其他专业，按学段和专业选择类别", 4,
                                  英语基础="比较熟练", 听力理解="了解基础", 阅读理解="了解基础", 写作能力="了解基础"),
    )
    yield dict(
        name="中国国际大学生创新大赛", abbr="国创赛", edition="2026 · 高教主赛道", status="报名已截止",
        intro="组队解决一个真实需求，做出产品原型或服务方案，用调研和试用结果进行路演。",
        organizer="教育部等部门和江苏省人民政府", format="团队 3–15 人（含负责人，可跨校）", groups="本科生组、研究生组，各设创意组和创业组",
        task=("以本科生创意组为例，假如你发现同学很难找到空自习室，可以先访谈同学，做出查询原型，再记录试用后找座位节省的时间。队员可以分工做调研、设计、开发、商业分析和路演。\n"
              "项目依次参加校级初赛、省级复赛和总决赛。准备项目计划书、展示 PPT 和实践证据。入围总决赛后要核对材料，已注册的项目还需提供登记和财务等证明。"),
        audience=("高教主赛道面向不同专业的学生，团队成员都要实际参与项目。参赛学生须在 1991 年 3 月 1 日及以后出生。每个项目只能选一个赛道，每人每个赛道最多参加一个项目。\n"
                  "本科生创意组要求成员为全日制在校本专科生，已有成型的产品原型或服务模式，通知下发前未登记注册。创业组面向通知下发前已注册的项目，负责人须为企业法定代表人且持股至少 10%，成员合计持股至少三分之一。毕业年限、成果转化及其他赛道条件见参赛方案。"),
        registration=("先向学校创新创业部门了解校赛安排。负责人登录全国大学生创业服务网，按学籍、项目注册情况选赛道和组别，邀请成员并提交材料。全国报名截止后项目关键信息锁定。入围团队按学校通知补齐材料，由省级部门推荐到总决赛。"),
        dates=[
            milestone("全国开放报名", "2026-08-10", "负责人在全国大学生创业服务网填报。"),
            milestone("全国报名截止", "2026-09-25T12:00", "校赛选拔时间由学校另行安排。"),
            milestone("总决赛报送通知", "2026-12-15", "入围团队核对计划书、展示 PPT 和证明材料。"),
            milestone("省级推荐报送截止", "2026-12-21T12:00", "由省级部门提交总决赛项目，学生不能在此节点补报名。"),
        ],
        official=[
            link("教育部 · 关于举办中国国际大学生创新大赛（2026）的通知", "https://hudong.moe.gov.cn/srcsite/A08/s5672/202607/t20260731_1445670.html", "notice"),
            link("教育部 · 高教主赛道参赛方案", "https://hudong.moe.gov.cn/srcsite/A08/s5672/202607/W020260731408855761133.pdf"),
            link("组委会 · 总决赛项目报送通知及材料要求", "https://cy.ncss.cn/information/2c93f4c6a24fdb0801a278cd0e21000a", "schedule"),
            link("全国大学生创业服务网 · 报名入口", "https://cy.ncss.cn/"),
        ],
        school_signup="待补充", school_award="待补充", school=[
            link("武汉理工大学 · 创新大赛备赛与项目培育", "https://news.whut.edu.cn/zhxw/202604/t20260427_1396383.shtml")],
        benefits=("武理工往届参考 · A1 类团队赛。教育部本届通知明确禁止将获奖与学生综评、推免简单挂钩。\n"
                  "保研加分\n保留本人分工、项目贡献和获奖证明。获奖或团队署名顺序不能直接换算为本届推免分。\n"
                  "综测学习竞赛奖励分\n申报时附上证书、成员名单和实践记录，由学院审核个人贡献和奖项认定。"),
        requirements=requirements("创新创业", "经管、设计、工科、医学、农学等专业，适合跨专业合作", 8,
                                  团队协作="比较熟练", 商业分析="了解基础", 路演能力="了解基础", 用户调研="了解基础"),
    )
