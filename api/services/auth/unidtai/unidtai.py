import requests
import time
from typing import Dict, Optional
from configs import dify_config

url = f"{dify_config.UNIDTAI_BASE_API}/admin-api/system/auth/client-login"
client_id = dify_config.UNIDTAI_CLIENT_ID
client_secret = dify_config.UNIDTAI_CLIENT_SECRET
user_tokens: Dict[str, Dict] = {}

class UnidtaiAuth:

    def __init__(self):
        self.client_id = client_id
        self.client_secret = client_secret
        self.user_tokens = user_tokens
        
    @staticmethod
    def get_login_token(username: str) -> Dict:
        """
        获取用户的登录token，如果token未过期则直接返回，否则请求新token

        :param username: 用户名
        :return: 包含登录信息的字典
        """
        current_time = int(time.time() * 1000)  # 当前时间戳（毫秒）

        # 检查是否有缓存的token且未过期
        if username in user_tokens:
            token_info = user_tokens[username]
            if token_info['expiresTime'] > current_time:
                return token_info['accessToken']

        # 请求新token
        payload = {"email": username, "clientId": client_id, "clientSecret": client_secret}

        try:
            response = requests.post(url, json=payload)
            response.raise_for_status()
            data = response.json()

            if data.get('code') == 0 and 'data' in data:
                token_info = data['data']
                user_tokens[username] = token_info
                return token_info['accessToken']
            else:
                raise Exception(f"登录失败: {data.get('msg', '未知错误')}")

        except requests.exceptions.RequestException as e:
            raise Exception(f"登录失败: {e}")

# 使用示例
if __name__ == "__main__":
    auth = UnidtaiAuth()
    username = "aojie.zhang@unidt.com"
    password = "your_password"

    # 首次登录
    result = UnidtaiAuth.get_login_token(username)
    print("首次登录结果:", result)

    # 再次请求（应该返回缓存的token）
    result = auth.get_login_token(username)
    print("再次请求结果:", result)
