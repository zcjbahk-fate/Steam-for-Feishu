import requests
import time
import os
import tempfile
from typing import Optional, Dict, List, Tuple


class FeishuBitableAPI:
    BASE_URL = "https://open.feishu.cn/open-apis"

    REVIEW_OPTIONS = [
        "好评如潮",
        "特别好评", 
        "多半好评",
        "褒贬不一",
        "多半差评",
        "特别差评",
        "差评如潮",
        "暂无评价"
    ]

    def __init__(self, app_id: str, app_secret: str):
        self.app_id = app_id
        self.app_secret = app_secret
        self.access_token = None
        self.token_expires_at = 0
        self.file_token_cache = {}

    def get_tenant_access_token(self) -> str:
        if self.access_token and time.time() < self.token_expires_at:
            return self.access_token

        url = f"{self.BASE_URL}/auth/v3/tenant_access_token/internal"
        payload = {
            "app_id": self.app_id,
            "app_secret": self.app_secret
        }
        headers = {"Content-Type": "application/json; charset=utf-8"}
        
        response = requests.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
        
        if data.get("code") != 0:
            raise Exception(f"获取access_token失败: {data.get('msg')}")
        
        self.access_token = data["tenant_access_token"]
        self.token_expires_at = time.time() + data.get("expire", 7200) - 300
        return self.access_token

    def _get_headers(self) -> dict:
        token = self.get_tenant_access_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8"
        }

    def _get_upload_headers(self) -> dict:
        token = self.get_tenant_access_token()
        return {
            "Authorization": f"Bearer {token}"
        }

    def upload_image_to_bitable(self, app_token: str, image_url: str, file_name: str = "cover.jpg", max_retries: int = 3) -> Optional[str]:
        if image_url in self.file_token_cache:
            return self.file_token_cache[image_url]
        
        for attempt in range(max_retries):
            try:
                img_response = requests.get(image_url, timeout=15)
                if img_response.status_code != 200:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                
                image_data = img_response.content
                if len(image_data) < 100:
                    return None
                
                url = f"{self.BASE_URL}/drive/v1/medias/upload_all"
                
                files = {
                    'file': (file_name, image_data, 'image/jpeg')
                }
                data = {
                    'file_name': file_name,
                    'parent_type': 'bitable_image',
                    'parent_node': app_token,
                    'size': str(len(image_data))
                }
                
                response = requests.post(
                    url, 
                    headers=self._get_upload_headers(),
                    files=files,
                    data=data,
                    timeout=30
                )
                
                result = response.json()
                if result.get("code") == 0:
                    file_token = result.get("data", {}).get("file_token")
                    if file_token:
                        self.file_token_cache[image_url] = file_token
                        return file_token
                
                time.sleep(0.5 * (attempt + 1))
            except Exception as e:
                time.sleep(0.5 * (attempt + 1))
                continue
        
        return None

    def list_tables(self, app_token: str) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables"
        response = requests.get(url, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def get_table_fields(self, app_token: str, table_id: str) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/fields"
        response = requests.get(url, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def create_table(self, app_token: str, table_name: str, fields: list) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables"
        payload = {
            "table": {
                "name": table_name,
                "default_view_name": "默认视图",
                "fields": fields
            }
        }
        response = requests.post(url, json=payload, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def list_all_records(self, app_token: str, table_id: str) -> List[dict]:
        all_records = []
        page_token = None
        
        while True:
            url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records"
            params = {"page_size": 500}
            if page_token:
                params["page_token"] = page_token
            
            response = requests.get(url, params=params, headers=self._get_headers())
            response.raise_for_status()
            result = response.json()
            
            if result.get("code") != 0:
                break
            
            items = result.get("data", {}).get("items", [])
            all_records.extend(items)
            
            page_token = result.get("data", {}).get("page_token")
            if not page_token or not result.get("data", {}).get("has_more", False):
                break
        
        return all_records

    def list_records(self, app_token: str, table_id: str, page_size: int = 500) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records"
        params = {"page_size": page_size}
        response = requests.get(url, params=params, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def create_record(self, app_token: str, table_id: str, fields: dict) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records"
        payload = {"fields": fields}
        response = requests.post(url, json=payload, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def batch_create_records(self, app_token: str, table_id: str, records: list) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create"
        payload = {
            "records": [{"fields": record} for record in records]
        }
        response = requests.post(url, json=payload, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def prepare_record_for_sync(self, app_token: str, record: dict) -> dict:
        processed = {}
        
        for key, value in record.items():
            if key == "封面" and isinstance(value, dict):
                cover_url = value.get("link", "")
                if cover_url:
                    file_token = self.upload_image_to_bitable(app_token, cover_url)
                    if file_token:
                        processed[key] = [{"file_token": file_token}]
            elif key == "评价" and isinstance(value, str):
                review_name = self._extract_review_category(value)
                if review_name:
                    processed[key] = review_name
            elif key == "游戏标签" and isinstance(value, list):
                processed[key] = value if value else []
            elif key == "最后游玩时间" and isinstance(value, (int, float)):
                if value > 0:
                    processed[key] = int(value * 1000)
                else:
                    processed[key] = None
            else:
                processed[key] = value
        
        return processed

    def _extract_review_category(self, review_text: str) -> Optional[str]:
        if not review_text or review_text in ["需获取详情", "获取失败"]:
            return "暂无评价"
        
        for option in self.REVIEW_OPTIONS:
            if option in review_text:
                return option
        
        return "暂无评价"

    def sync_records_with_upsert(
        self, 
        app_token: str, 
        table_id: str, 
        new_records: list,
        progress_callback=None
    ) -> Tuple[int, int, int, List[str]]:
        existing_records = self.list_all_records(app_token, table_id)
        existing_map = {}
        for rec in existing_records:
            fields = rec.get("fields", {})
            game_name = fields.get("游戏名称", "")
            if game_name:
                existing_map[game_name] = {
                    "record_id": rec.get("record_id"),
                    "fields": fields
                }
        
        new_games_map = {}
        for rec in new_records:
            game_name = rec.get("游戏名称", "")
            if game_name:
                new_games_map[game_name] = rec
        
        to_insert = []
        to_update = []
        to_delete = []
        errors = []
        
        for name, rec in new_games_map.items():
            if name not in existing_map:
                to_insert.append(rec)
            else:
                to_update.append({
                    "record_id": existing_map[name]["record_id"],
                    "fields": rec
                })
        
        for name, existing in existing_map.items():
            if name not in new_games_map:
                to_delete.append(existing["record_id"])
        
        total_ops = len(to_insert) + len(to_update) + len(to_delete)
        current_op = 0
        
        inserted_count = 0
        if to_insert:
            batch_size = 50
            for i in range(0, len(to_insert), batch_size):
                batch = to_insert[i:i+batch_size]
                processed_batch = []
                for rec in batch:
                    processed = self.prepare_record_for_sync(app_token, rec)
                    processed_batch.append(processed)
                    current_op += 1
                    if progress_callback:
                        progress_callback(current_op, total_ops, f"新增游戏: {rec.get('游戏名称', '')[:20]}")
                
                try:
                    result = self.batch_create_records(app_token, table_id, processed_batch)
                    if result.get("code") == 0:
                        inserted_count += len(processed_batch)
                    else:
                        errors.append(f"新增失败: {result.get('msg')}")
                except Exception as e:
                    errors.append(f"新增异常: {str(e)}")
        
        updated_count = 0
        if to_update:
            for item in to_update:
                try:
                    processed = self.prepare_record_for_sync(app_token, item["fields"])
                    result = self.update_record(app_token, table_id, item["record_id"], processed)
                    if result.get("code") == 0:
                        updated_count += 1
                    current_op += 1
                    if progress_callback:
                        progress_callback(current_op, total_ops, f"更新游戏: {item['fields'].get('游戏名称', '')[:20]}")
                except Exception as e:
                    errors.append(f"更新失败 {item['fields'].get('游戏名称', '')}: {str(e)}")
                    current_op += 1
        
        deleted_count = 0
        if to_delete:
            batch_size = 50
            for i in range(0, len(to_delete), batch_size):
                batch = to_delete[i:i+batch_size]
                try:
                    result = self.batch_delete_records(app_token, table_id, batch)
                    if result.get("code") == 0:
                        deleted_count += len(batch)
                except Exception as e:
                    errors.append(f"删除异常: {str(e)}")
                
                current_op += len(batch)
                if progress_callback:
                    progress_callback(current_op, total_ops, "删除旧记录...")
        
        return inserted_count, updated_count, deleted_count, errors

    def batch_create_records_with_attachments(self, app_token: str, table_id: str, records: list, progress_callback=None) -> dict:
        processed_records = []
        total = len(records)
        
        for idx, record in enumerate(records):
            processed = self.prepare_record_for_sync(app_token, record)
            processed_records.append(processed)
            
            if progress_callback and (idx + 1) % 5 == 0:
                progress_callback(idx + 1, total, "处理游戏数据...")
        
        batch_size = 50
        all_results = {"code": 0, "data": {"records": []}}
        
        for i in range(0, len(processed_records), batch_size):
            batch = processed_records[i:i+batch_size]
            url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create"
            payload = {
                "records": [{"fields": rec} for rec in batch]
            }
            response = requests.post(url, json=payload, headers=self._get_headers())
            response.raise_for_status()
            result = response.json()
            
            if result.get("code") != 0:
                return result
            
            all_results["data"]["records"].extend(result.get("data", {}).get("records", []))
            
            if progress_callback:
                progress_callback(min(i + batch_size, total), total, "写入记录中...")
        
        return all_results

    def update_record(self, app_token: str, table_id: str, record_id: str, fields: dict) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records/{record_id}"
        payload = {"fields": fields}
        response = requests.put(url, json=payload, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def batch_update_records(self, app_token: str, table_id: str, records: list) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_update"
        payload = {"records": records}
        response = requests.post(url, json=payload, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def delete_record(self, app_token: str, table_id: str, record_id: str) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records/{record_id}"
        response = requests.delete(url, headers=self._get_headers())
        response.raise_for_status()
        return response.json()

    def batch_delete_records(self, app_token: str, table_id: str, record_ids: list) -> dict:
        url = f"{self.BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_delete"
        payload = {"records": record_ids}
        response = requests.post(url, json=payload, headers=self._get_headers())
        response.raise_for_status()
        return response.json()


def get_default_game_fields() -> list:
    review_options = [{"name": opt} for opt in FeishuBitableAPI.REVIEW_OPTIONS]
    
    return [
        {"field_name": "游戏名称", "type": 1},
        {"field_name": "封面", "type": 17},
        {"field_name": "总游戏时长(小时)", "type": 2},
        {"field_name": "最近两周游戏时长(小时)", "type": 2},
        {"field_name": "最后游玩时间", "type": 5},
        {"field_name": "成就进度", "type": 1},
        {"field_name": "评价", "type": 3, "property": {"options": review_options}},
        {"field_name": "游戏标签", "type": 4}
    ]


def test_feishu_api(app_id: str, app_secret: str) -> tuple[bool, str]:
    try:
        feishu = FeishuBitableAPI(app_id, app_secret)
        token = feishu.get_tenant_access_token()
        if token:
            return True, "飞书API连接成功！"
        return False, "获取access_token失败"
    except requests.exceptions.HTTPError as e:
        return False, f"HTTP错误: {e.response.status_code}"
    except Exception as e:
        error_msg = str(e)
        if "app_id or app_secret invalid" in error_msg.lower() or "10014" in error_msg:
            return False, "App ID或App Secret无效"
        return False, f"连接失败: {error_msg}"


def test_bitable_access(app_id: str, app_secret: str, app_token: str) -> tuple[bool, str, Optional[list]]:
    try:
        feishu = FeishuBitableAPI(app_id, app_secret)
        result = feishu.list_tables(app_token)
        
        if result.get("code") != 0:
            error_msg = result.get("msg", "未知错误")
            if "permission" in error_msg.lower():
                return False, "没有权限访问该多维表格，请检查应用权限配置", None
            return False, f"访问失败: {error_msg}", None
        
        tables = result.get("data", {}).get("items", [])
        return True, f"成功访问多维表格，共有 {len(tables)} 个数据表", tables
    except Exception as e:
        return False, f"访问失败: {str(e)}", None
