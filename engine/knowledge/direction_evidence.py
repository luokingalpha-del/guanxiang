# -*- coding: utf-8 -*-
"""方向证据补充（方案 R 第二步）：学业 / 成长两个方向缺材料时的"通行说法"。

为什么单独一张表：
- 这两个方向的原典条目极少（八字 2 条、紫微 3 条），一张盘常常一条都匹配不上，
  模型只能自由发挥——写出来最"通用"，也就是用户说的"六个方向一个味"；
- 但补进去的不能冒充原典：它们没有逐字原文，必须 `verbatim=False`、
  `source="通行说法（本工具整理）"`，读者侧 `resolve` 会自动过滤掉；
- 放在独立文件里，加了几条、谁加的，一眼能数清。

写法要求：每条都要能被盘面回答（`fields`），claim 要写成"什么条件下会怎样"，
不写形容词。`counter` 写它在什么情况下不成立。
"""

from __future__ import annotations

DIRECTION_EVIDENCE: dict[str, list[dict[str, str]]] = {
    "academic": [
        {"id": "ev.academic.framework_first",
         "claim": "拿到新材料先想知道它归在哪一类、和已知的什么连着；目录与大纲没建立之前，"
                  "细节读进去也留不住。",
         "counter": "材料本身是零散技巧（单题、单词）时，先看框架反而拖慢，直接做题更有效。",
         "fields": "印星 + 文昌 + 命宫"},
        {"id": "ev.academic.output_memory",
         "claim": "默读时觉得都懂，一合上书就说不清；写一段、讲一遍、做一道题之后才真正记住。",
         "counter": "面对需要大量记忆的清单型内容时，先输出反而耗时，先过一遍再输出更稳。",
         "fields": "食伤 + 文曲"},
        {"id": "ev.academic.company_effect",
         "claim": "一个人对着书能坐住的时间有限；身边有同学在学、有人在比进度时，"
                  "同样的材料能多坐一小时。",
         "counter": "同伴进度差太远时，比较会变成压力，反而更坐不住。",
         "fields": "文昌在仆役/兄弟 + 命宫"},
        {"id": "ev.academic.exam_prep",
         "claim": "评估型任务的稳定做法是「先做一遍真题，再回头补缺口」，"
                  "而不是从头把书看完。",
         "counter": "基础缺口太大时，直接做真题只会反复错，得先补一轮基础。",
         "fields": "印星 + 文昌 + 流年"},
        {"id": "ev.academic.too_much_material",
         "claim": "卡住常常不是看不懂，而是材料太多、不知道从哪本开始，于是迟迟不开始。",
         "counter": "材料少但难度高时，卡住是真的不会，不是选择太多。",
         "fields": "印过旺 / 忌神 + 命宫"},
        {"id": "ev.academic.change_scene",
         "claim": "在同一张桌子上学不进去时，换到图书馆、自习室或另一座城市，"
                  "往往能重新启动。",
         "counter": "换场只是新鲜感，两周后回到原样时，说明问题在方法不在环境。",
         "fields": "迁移宫 + 第九宫"},
    ],
    "study": [
        {"id": "ev.study.project_driven",
         "claim": "长出新东西靠的是做完一个具体项目，而不是先听完一门课；"
                  "有交付物时，学得最快。",
         "counter": "项目难度远超当前水平时，先补基础再上手更省时间。",
         "fields": "食伤 + 迁移 + 驿马"},
        {"id": "ev.study.new_reference",
         "claim": "看到比自己走得远的人或资料时，进步最快；参照物一撤，动力跟着松。",
         "counter": "参照物遥不可及时，会变成仰望而不是行动。",
         "fields": "迁移宫 + 第九宫"},
        {"id": "ev.study.self_judgement",
         "claim": "停住常来自自我审判：先想自己够不够格、方法对不对，于是迟迟不开始。",
         "counter": "已经连续失败两次时，停下来复盘是必要的，不是拖延。",
         "fields": "地空 / 陀罗 / 自刑"},
        {"id": "ev.study.small_bet",
         "claim": "换场之前先钉一个可回撤的小落点（先兼职、先试课、先短住），"
                  "迁移才带来增量，而不是只耗不增。",
         "counter": "机会窗口很短（一次性名额）时，先接受再补落点更实际。",
         "fields": "迁移 + 大运"},
        {"id": "ev.study.drop_one_line",
         "claim": "同时追三条线时，通常三条都停；砍到一条，剩下的那条才动得起来。",
         "counter": "三条线互相供养时（工作养作品、作品带工作），并行是必要的。",
         "fields": "福德宫 + 耗泄"},
        {"id": "ev.study.external_deadline",
         "claim": "没有外部期限时，成长类的事最容易一直往后排；给自己定一个公开的交付日，"
                  "进度才动。",
         "counter": "外部期限过密时，只剩应付，学不到新东西。",
         "fields": "七杀 + 大运"},
    ],
}


def evidence_for(focus: str | None) -> list[dict[str, str]]:
    """本方向的补充证据；没有就返回空列表。"""
    return DIRECTION_EVIDENCE.get((focus or "").strip(), [])
