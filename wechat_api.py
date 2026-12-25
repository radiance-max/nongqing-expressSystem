import requests
import os
import hashlib
from flask import request
from config import WECHAT_TOKEN, WECHAT_APPID, WECHAT_APPSECRET, POSTER_SAVE_DIR, WECHAT_PUSH_USER_LIST

# 获取全局AccessToken
def get_access_token():
    url = "https://api.weixin.qq.com/cgi-bin/token"
    params = {
        "grant_type": "client_credential",
        "appid": WECHAT_APPID,
        "secret": WECHAT_APPSECRET
    }
    try:
        res = requests.get(url, params=params, timeout=10)
        res.raise_for_status()
        result = res.json()
        if "access_token" in result:
            return result["access_token"]
        else:
            raise Exception(f"Token获取失败：{result.get('errmsg', '未知错误')}")
    except Exception as e:
        print(f"[微信] 获取Access Token出错：{str(e)}")
        return None

# 上传临时图片素材（保留原有逻辑）
def upload_poster_to_wechat(img_filename):
    access_token = get_access_token()
    if not access_token:
        return None
    upload_url = f"https://api.weixin.qq.com/cgi-bin/media/upload?access_token={access_token}&type=image"
    poster_path = os.path.join(POSTER_SAVE_DIR, img_filename)
    try:
        with open(poster_path, "rb") as f:
            files = {"media": f}
            res = requests.post(upload_url, files=files, timeout=20)
            res.raise_for_status()
            result = res.json()
            if "media_id" in result:
                print(f"[微信] 临时海报上传成功，media_id：{result['media_id']}")
                return result["media_id"]
            else:
                raise Exception(f"接口返回错误：{result.get('errmsg', '无media_id返回')}")
    except Exception as e:
        print(f"[微信] 海报上传出错：{str(e)}")
        return None

# 新增：推送纯文本消息
def send_text_msg(content, target_openid):
    access_token = get_access_token()
    if not access_token:
        return False
    send_url = f"https://api.weixin.qq.com/cgi-bin/message/custom/send?access_token={access_token}"
    data = {
        "touser": target_openid,
        "msgtype": "text",
        "text": {"content": content}
    }
    res = requests.post(send_url, json=data, timeout=10).json()
    if res.get("errcode") == 0:
        print("文字消息推送成功")
        return True
    print("文字推送失败：", res)
    return False

# 新增：推送纯图片消息（你历史成功发送图片的原生格式）
def send_image_msg(media_id, target_openid):
    access_token = get_access_token()
    if not access_token:
        return False
    send_url = f"https://api.weixin.qq.com/cgi-bin/message/custom/send?access_token={access_token}"
    data = {
        "touser": target_openid,
        "msgtype": "image",
        "image": {"media_id": media_id}
    }
    res = requests.post(send_url, json=data, timeout=10).json()
    if res.get("errcode") == 0:
        print("图片消息推送成功")
        return True
    print("图片推送失败：", res)
    return False

# 废弃旧图文推送函数send_custom_news_msg，彻底不用news类型
# -------------------------- 微信后台Token校验路由（保留不变） --------------------------
from web_app import app
@app.route("/wechat", methods=["GET", "POST"])
def wechat_verify():
    if request.method == "GET":
        signature = request.args.get("signature")
        timestamp = request.args.get("timestamp")
        nonce = request.args.get("nonce")
        echostr = request.args.get("echostr")

        print(f"[微信校验日志] 传入签名：{signature}")
        print(f"[微信校验日志] 配置Token：{WECHAT_TOKEN}")

        temp_list = [WECHAT_TOKEN, timestamp, nonce]
        temp_list.sort()
        temp_str = "".join(temp_list)
        sha1_hash = hashlib.sha1(temp_str.encode("utf-8"))
        calc_sign = sha1_hash.hexdigest()

        print(f"[微信校验日志] 本地计算签名：{calc_sign}")
        if calc_sign == signature:
            return echostr
        else:
            return "校验失败", 403
    else:
        return "success"
# 新增：批量群发全部用户（适配你页面一键推送功能）
def batch_push_all_user(media_id, text_content):
    success_cnt = 0
    fail_cnt = 0
    user_list = WECHAT_PUSH_USER_LIST
    if not isinstance(user_list, list) or len(user_list) == 0:
        print("[微信] 推送用户列表为空，请检查config配置WECHAT_PUSH_USER_LIST")
        return (0, 1)
    for openid in user_list:
        print(f"正在推送用户：{openid}")
        # 移除文字消息发送，只推送图片海报
        img_ok = send_image_msg(media_id, openid)
        if img_ok:
            success_cnt += 1
            print(f"{openid} 图片海报推送成功")
        else:
            fail_cnt += 1
            print(f"{openid} 图片海报推送失败")
    print(f"[微信] 批量推送完成：成功{success_cnt}人，失败{fail_cnt}人")
    return (success_cnt, fail_cnt)
# 本地调试入口
if __name__ == "__main__":
    test_poster_name = "weather_poster.png"
    test_user_openid = "填写你的测试号OpenID"
    media_id = upload_poster_to_wechat(test_poster_name)
    if media_id:
        send_text_msg("【今日农事提醒】高温抗旱农事方案详情见下方海报", test_user_openid)
        send_image_msg(media_id, test_user_openid)