"""全部界线都在这里。只看 2019-06-30 以前的数据定的（太冷名单那几条看到 8 月底），定完就不改。"""
from datetime import date

FIRST_DAY = date(2018, 7, 1)
LAST_DAY = date(2019, 12, 27)          # 之后是年底放假
SENSORS_BACK = date(2019, 3, 7)        # 温度计 3 月 6 日下午装回来，从第二天算起
LEARN_END = date(2019, 7, 1)           # 学：这一天以前
ADJUST = (date(2019, 7, 1), date(2019, 8, 31))
EXAM = (date(2019, 9, 1), LAST_DAY)
REHEARSALS = {                         # 彩排：名字 -> (学到哪天以前, 调, 假考题)
    "7到8月": (date(2019, 5, 1), (date(2019, 5, 1), date(2019, 6, 30)), ADJUST),
    "5到6月": (date(2019, 3, 7), (date(2019, 3, 7), date(2019, 4, 30)), (date(2019, 5, 1), date(2019, 6, 30))),
}

TARGET = 25                            # 降到几度算凉下来，假设
MAX_LEAD = 60                          # 最多提前几分钟
MAX_COMP_AFTER = 15                    # 开机后压缩机超过这么多分钟才转，是先吹风，不算制冷开始
MIN_READINGS = 50                      # 开机后 61 分钟里至少要有这么多次温度读数
ASK_FIRST = {"2楼2区"}                  # 夜里有机器在转，可能是设备间：调温度以前也先问
BAD_SENSOR = {"5楼1区"}                # 读数不可信，凡是说温度的地方都不算
RECENT = 20                            # “最近”指这个区最近多少次开机
READY_SHARE = 0.97                     # 余量要让调的那一段里百分之几的次数准时。每个区约 40 次，就是最多迟到 1 次
SPARE = 2                              # 再加几分钟保险，四种办法一样加

PASS_ALL = 0.95                        # 及格线：全体准时
PASS_AREA = 0.90                       # 及格线：每个区准时
PASS_MINUTES = 5                       # 及格线：至少短几分钟
MIN_AREA_COUNT = 20                    # 次数比这少的区只列出来，不判
RESAMPLES = 2000
