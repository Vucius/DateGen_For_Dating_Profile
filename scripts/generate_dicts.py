# SPDX-License-Identifier: MIT
import os
import json

def main():
    # Base directory
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dicts_dir = os.path.join(base_dir, "dicts")
    datasets_dir = os.path.join(base_dir, "datasets")
    
    # Create directories if they do not exist
    os.makedirs(dicts_dir, exist_ok=True)
    os.makedirs(datasets_dir, exist_ok=True)
    
    # Create .gitkeep in datasets/
    with open(os.path.join(datasets_dir, ".gitkeep"), "w") as f:
        pass

    # 56 Ethnic Groups of China
    chinese_ethnic_groups = [
        "汉族", "壮族", "满族", "回族", "苗族", "维吾尔族", "土家族", "彝族", "蒙古族", "藏族",
        "布依族", "侗族", "瑶族", "朝鲜族", "白族", "哈尼族", "哈萨克族", "黎族", "傣族", "畲族",
        "傈僳族", "东乡族", "拉祜族", "水族", "佤族", "纳西族", "羌族", "土族", "仫佬族", "锡伯族",
        "柯尔克孜族", "达斡尔族", "景颇族", "毛南族", "撒拉族", "布朗族", "塔吉克族", "阿昌族", "普米族",
        "鄂温克族", "怒族", "京族", "基诺族", "德昂族", "保安族", "俄罗斯族", "裕固族", "乌孜别克族",
        "门巴族", "鄂伦春族", "独龙族", "塔塔尔族", "赫哲族", "高山族", "珞巴族", "仡佬族"
    ]
    # Ensure unique list of 56 ethnic groups
    chinese_ethnic_groups = list(dict.fromkeys(chinese_ethnic_groups))

    # All Dictionaries
    dictionaries = {
        "gender": ["男", "女"],
        "sexual_orientation": ["异性恋", "同性恋", "双性恋"],
        "marital_status": ["未婚单身", "离异单身", "丧偶单身", "恋爱中/有伴侣", "已婚"],
        "offspring": ["无子女", "有子女且由我抚养", "有子女且对方抚养"],
        "industries": [
            "互联网/IT", "金融/银行/投资", "教育/科研", "医疗/健康/生物", 
            "公务员/公共服务", "媒体/广告/艺术", "建筑/房地产", "消费品/零售", 
            "传统制造/工业", "交通/物流/仓储", "餐饮/旅游/服务业", "学生", "自由职业", "其他"
        ],
        "income_brackets": ["10万以下", "10-20万", "20-30万", "30-50万", "50万以上"],
        "education": ["高中及以下", "大专", "本科", "硕士", "博士"],
        "health_status": ["健康", "亚健康/有轻微慢性病", "有重大疾病/残疾"],
        "credit_rating": ["征信优秀/无逾期", "有少许逾期已还清", "有严重逾期/黑名单", "征信一般", "征信较好"],
        "mbti": [
            "INTJ", "INTP", "ENTJ", "ENTP", "INFJ", "INFP", "ENFJ", "ENFP",
            "ISTJ", "ISFJ", "ESTJ", "ESFJ", "ISTP", "ISFP", "ESTP", "ESFP"
        ],
        "attachment_style": ["安全型", "焦虑型", "回避型", "恐惧型", "无"],
        "emotional_needs": ["陪伴与分享", "情绪价值与理解", "精神共鸣/共同成长", "实际生活的互助与支持"],
        "deal_breakers": ["有出轨家暴史", "黄赌毒等不良嗜好", "严重冷暴力", "妈宝/巨婴", "负债严重"],
        "values_priority": ["事业成就", "家庭温馨", "个人自由", "物质享受", "精神追求"],
        "consumption_view": ["极简节约型", "理性消费型", "适度享受型", "奢华悦己型"],
        "family_background": {
            "sibling_status": ["独生子女", "有兄弟姐妹"],
            "parents_social_security": ["父母均有社保", "均无社保"],
            "parents_relationship": ["父母和睦", "父母离异"]
        },
        "family_view": ["传统顾家/渴望生子", "丁克主义/不要孩子", "希望丁宠(只养宠物)", "追求绝对平等与个人空间"],
        "race_ethnicity": {
            "chinese_ethnic_groups": chinese_ethnic_groups,
            "global_races": ["东亚人", "南亚人", "高加索人/白人", "非裔人", "拉美人", "混血/其他"]
        },
        "religion": ["无宗教/无神论者", "佛教", "基督教/天主教", "伊斯兰教", "道教", "其他宗教"],
        "smokes": ["从不吸烟", "偶尔吸/社交吸", "经常吸烟"],
        "drinks": ["从不饮酒", "偶尔饮/社交饮", "经常饮酒"],
        "alcohol_frequency": ["从不", "每月几次", "每周几次", "每天"],
        "drugs": ["从不接触", "偶尔接触", "经常接触"],
        "diet": ["荤素均沾", "素食主义", "清真饮食", "特定过敏/海鲜忌口"],
        "exercise": ["从不运动", "偶尔运动(每周1次以下)", "规律运动(每周1-3次)", "运动达人(每周4次以上)"],
        "travel_frequency": ["极少旅行", "每年1-2次", "每年多次", "常年旅行在路上"],
        "social_frequency": ["宅/极少社交", "偶尔社交(每周1次以下)", "社交达人(每周2次以上)"],
        "pets": ["喜欢猫", "喜欢狗", "猫狗双全", "不喜欢宠物", "对宠物过敏"],
        "languages": ["普通话", "英语", "粤语", "日语", "韩语", "德语", "法语", "其他"],
        "interest_tags": ["户外运动", "动漫游戏", "硬核科技", "音乐舞蹈", "文学阅读", "美食烹饪"],
        "music_pref": ["流行", "民谣", "摇滚", "说唱/嘻哈", "电子/电音", "古典", "爵士/蓝调", "古风"],
        "movie_pref": ["科幻/魔幻", "悬疑/推理", "爱情/剧情", "喜剧", "动作/冒险", "恐怖/惊悚", "纪录片"],
        "political_views": ["温和中立/不关心政治", "建制/保守主义", "自由/进步主义"],
        "distance_tolerance": ["仅同城同区", "接受同城跨区", "接受周边城市/同省", "接受全国异地", "接受全球异国"],
        "willing_to_move": ["随时愿意搬迁", "为了合适的人可以考虑", "完全不考虑搬迁"]
    }

    # Write each dictionary to a separate JSON file
    for name, content in dictionaries.items():
        file_path = os.path.join(dicts_dir, f"{name}.json")
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False, indent=2)
        print(f"Generated: {file_path}")

    print("\nAll dictionary files generated successfully!")

if __name__ == "__main__":
    main()
