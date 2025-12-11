import requests
from typing import Optional, List
from datetime import datetime
import time


class SteamAPI:
    BASE_URL = "https://api.steampowered.com"
    STORE_URL = "https://store.steampowered.com"
    
    REVIEW_TRANSLATIONS = {
        "Overwhelmingly Positive": "好评如潮",
        "Very Positive": "特别好评",
        "Positive": "好评",
        "Mostly Positive": "多半好评",
        "Mixed": "褒贬不一",
        "Mostly Negative": "多半差评",
        "Negative": "差评",
        "Very Negative": "特别差评",
        "Overwhelmingly Negative": "差评如潮",
        "No user reviews": "暂无评价",
        "": "暂无评价"
    }

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.tags_cache = {}

    def get_owned_games(self, steam_id: str, include_appinfo: bool = True, include_played_free_games: bool = True) -> dict:
        url = f"{self.BASE_URL}/IPlayerService/GetOwnedGames/v1/"
        params = {
            "key": self.api_key,
            "steamid": steam_id,
            "include_appinfo": include_appinfo,
            "include_played_free_games": include_played_free_games,
            "format": "json"
        }
        response = requests.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def get_player_summaries(self, steam_id: str) -> dict:
        url = f"{self.BASE_URL}/ISteamUser/GetPlayerSummaries/v2/"
        params = {
            "key": self.api_key,
            "steamids": steam_id,
            "format": "json"
        }
        response = requests.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def get_recent_games(self, steam_id: str, count: int = 10) -> dict:
        url = f"{self.BASE_URL}/IPlayerService/GetRecentlyPlayedGames/v1/"
        params = {
            "key": self.api_key,
            "steamid": steam_id,
            "count": count,
            "format": "json"
        }
        response = requests.get(url, params=params)
        response.raise_for_status()
        return response.json()

    def get_player_achievements(self, steam_id: str, app_id: int) -> Optional[dict]:
        try:
            url = f"{self.BASE_URL}/ISteamUserStats/GetPlayerAchievements/v1/"
            params = {
                "key": self.api_key,
                "steamid": steam_id,
                "appid": app_id,
                "format": "json"
            }
            response = requests.get(url, params=params, timeout=5)
            if response.status_code == 200:
                return response.json()
            return None
        except:
            return None

    def get_app_details(self, app_id: int, max_retries: int = 2) -> Optional[dict]:
        if app_id in self.tags_cache:
            return self.tags_cache[app_id]
        
        for attempt in range(max_retries):
            try:
                url = f"{self.STORE_URL}/api/appdetails"
                params = {
                    "appids": app_id,
                    "cc": "cn",
                    "l": "schinese"
                }
                response = requests.get(url, params=params, timeout=10)
                
                if response.status_code == 429:
                    time.sleep(1 * (attempt + 1))
                    continue
                
                if response.status_code == 200:
                    data = response.json()
                    if data and str(app_id) in data and data[str(app_id)].get("success"):
                        app_data = data[str(app_id)]["data"]
                        self.tags_cache[app_id] = app_data
                        return app_data
                return None
            except:
                time.sleep(0.5 * (attempt + 1))
                continue
        return None

    def get_chinese_name(self, app_id: int, fallback_name: str) -> str:
        app_details = self.get_app_details(app_id)
        if app_details:
            return app_details.get("name", fallback_name)
        return fallback_name

    def get_game_tags(self, app_id: int) -> List[str]:
        app_details = self.get_app_details(app_id)
        if not app_details:
            return []
        
        tags = []
        
        genres = app_details.get("genres", [])
        for genre in genres:
            desc = genre.get("description", "")
            if desc and desc not in tags:
                tags.append(desc)
        
        categories = app_details.get("categories", [])
        priority_categories = ["单人", "多人", "在线合作", "本地合作", "PvP", "局域网联机"]
        for cat in categories:
            desc = cat.get("description", "")
            if desc in priority_categories and desc not in tags:
                tags.append(desc)
        
        return tags[:10]

    def get_steam_review_summary(self, app_id: int, max_retries: int = 3) -> Optional[str]:
        for attempt in range(max_retries):
            try:
                url = f"{self.STORE_URL}/appreviews/{app_id}"
                params = {
                    "json": 1,
                    "language": "schinese",
                    "purchase_type": "all",
                    "num_per_page": 0
                }
                response = requests.get(url, params=params, timeout=10)
                
                if response.status_code == 429:
                    time.sleep(1 * (attempt + 1))
                    continue
                
                if response.status_code == 200:
                    data = response.json()
                    if data.get("success") == 1:
                        query_summary = data.get("query_summary", {})
                        review_score_desc = query_summary.get("review_score_desc", "")
                        total_positive = query_summary.get("total_positive", 0)
                        total_negative = query_summary.get("total_negative", 0)
                        total_reviews = total_positive + total_negative
                        
                        review_cn = self.REVIEW_TRANSLATIONS.get(review_score_desc, review_score_desc)
                        
                        if review_cn and total_reviews > 0:
                            positive_rate = round((total_positive / total_reviews) * 100) if total_reviews > 0 else 0
                            return f"{review_cn} ({positive_rate}%好评，共{total_reviews}条评价)"
                        elif total_reviews > 0:
                            positive_rate = round((total_positive / total_reviews) * 100)
                            return f"{positive_rate}%好评（{total_reviews}条评价）"
                        elif review_cn:
                            return review_cn
                        else:
                            return "暂无评价"
                    return "暂无评价"
                
                time.sleep(0.5 * (attempt + 1))
            except:
                time.sleep(0.5 * (attempt + 1))
                continue
        
        return "获取失败"

    def resolve_vanity_url(self, vanity_url: str) -> Optional[str]:
        url = f"{self.BASE_URL}/ISteamUser/ResolveVanityURL/v1/"
        params = {
            "key": self.api_key,
            "vanityurl": vanity_url,
            "format": "json"
        }
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get("response", {}).get("success") == 1:
            return data["response"]["steamid"]
        return None

    def calculate_achievement_progress(self, achievements_data: Optional[dict]) -> str:
        if not achievements_data:
            return "无成就"
        
        playerstats = achievements_data.get("playerstats", {})
        if not playerstats.get("success", False):
            return "无成就"
        
        achievements = playerstats.get("achievements", [])
        if not achievements:
            return "无成就"
        
        total = len(achievements)
        achieved = sum(1 for a in achievements if a.get("achieved", 0) == 1)
        percentage = round((achieved / total) * 100, 1) if total > 0 else 0
        
        return f"{achieved}/{total} ({percentage}%)"

    def format_games_for_bitable(self, games_data: dict, steam_id: str, fetch_details: bool = False, progress_callback=None) -> list:
        games = games_data.get("response", {}).get("games", [])
        formatted_games = []
        total_games = len(games)
        
        for idx, game in enumerate(games):
            app_id = game.get("appid")
            
            playtime_minutes = game.get("playtime_forever", 0)
            playtime_hours = round(playtime_minutes / 60, 1)
            
            last_played_timestamp = game.get("rtime_last_played", 0)
            
            playtime_2weeks_minutes = game.get("playtime_2weeks", 0)
            playtime_2weeks_hours = round(playtime_2weeks_minutes / 60, 1)
            
            cover_url = {
                "link": f"https://steamcdn-a.akamaihd.net/steam/apps/{app_id}/library_600x900.jpg",
                "text": game.get("name", "游戏封面")
            }
            
            achievement_progress = "获取中..."
            review_info = ""
            game_tags = []
            
            game_name = game.get("name", "未知")
            
            if fetch_details:
                chinese_name = self.get_chinese_name(app_id, game_name)
                game_name = chinese_name if chinese_name else game_name
                
                achievements_data = self.get_player_achievements(steam_id, app_id)
                achievement_progress = self.calculate_achievement_progress(achievements_data)
                
                review_summary = self.get_steam_review_summary(app_id)
                review_info = review_summary if review_summary else "暂无评价"
                
                game_tags = self.get_game_tags(app_id)
                
                if progress_callback:
                    progress_callback(idx + 1, total_games)
                
                time.sleep(0.15)
            else:
                achievement_progress = "需获取详情"
                review_info = "需获取详情"
            
            tags_for_feishu = game_tags if game_tags else []
            
            formatted_game = {
                "游戏名称": game_name,
                "封面": cover_url,
                "总游戏时长(小时)": playtime_hours,
                "最近两周游戏时长(小时)": playtime_2weeks_hours,
                "最后游玩时间": last_played_timestamp,
                "成就进度": achievement_progress,
                "评价": review_info,
                "游戏标签": tags_for_feishu
            }
            formatted_games.append(formatted_game)
        
        formatted_games.sort(key=lambda x: x["总游戏时长(小时)"], reverse=True)
        
        return formatted_games

    def format_games_basic(self, games_data: dict) -> list:
        games = games_data.get("response", {}).get("games", [])
        formatted_games = []
        
        for game in games:
            app_id = game.get("appid")
            
            playtime_minutes = game.get("playtime_forever", 0)
            playtime_hours = round(playtime_minutes / 60, 1)
            
            last_played_timestamp = game.get("rtime_last_played", 0)
            
            playtime_2weeks_minutes = game.get("playtime_2weeks", 0)
            playtime_2weeks_hours = round(playtime_2weeks_minutes / 60, 1)
            
            cover_url = {
                "link": f"https://steamcdn-a.akamaihd.net/steam/apps/{app_id}/library_600x900.jpg",
                "text": game.get("name", "游戏封面")
            }
            
            formatted_game = {
                "游戏名称": game.get("name", "未知"),
                "封面": cover_url,
                "总游戏时长(小时)": playtime_hours,
                "最近两周游戏时长(小时)": playtime_2weeks_hours,
                "最后游玩时间": last_played_timestamp,
                "成就进度": "需获取详情",
                "评价": "需获取详情",
                "游戏标签": []
            }
            formatted_games.append(formatted_game)
        
        formatted_games.sort(key=lambda x: x["总游戏时长(小时)"], reverse=True)
        
        return formatted_games


def test_steam_api(api_key: str, steam_id: str) -> tuple[bool, str]:
    try:
        steam = SteamAPI(api_key)
        result = steam.get_player_summaries(steam_id)
        players = result.get("response", {}).get("players", [])
        if players:
            return True, f"连接成功！用户名: {players[0].get('personaname', '未知')}"
        return False, "未找到该Steam用户"
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 403:
            return False, "API密钥无效"
        elif e.response.status_code == 401:
            return False, "未授权访问"
        return False, f"HTTP错误: {e.response.status_code}"
    except Exception as e:
        return False, f"连接失败: {str(e)}"
