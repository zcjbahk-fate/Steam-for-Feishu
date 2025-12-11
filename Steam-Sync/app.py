import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import json
from datetime import datetime
from steam_api import SteamAPI, test_steam_api
from feishu_api import FeishuBitableAPI, test_feishu_api, test_bitable_access, get_default_game_fields
from streamlit_local_storage import LocalStorage

st.set_page_config(
    page_title="Steam游戏同步到飞书多维表格",
    page_icon="🎮",
    layout="wide"
)

local_storage = LocalStorage()

components.html("""
<script>
// 汉化右上角按钮
function translateButtons() {
    const translations = {
        'Rerun': '重新运行',
        'Always rerun': '始终重新运行',
        'Settings': '设置',
        'About': '关于',
        'Report a bug': '报告问题',
        'Get help': '获取帮助',
        'Clear cache': '清除缓存',
        'Record a screencast': '录制屏幕',
        'Print': '打印'
    };
    
    const root = window.parent.document;
    root.querySelectorAll('button, span, div, li').forEach(el => {
        const text = el.textContent?.trim();
        if (translations[text]) {
            el.textContent = translations[text];
        }
    });
}

// 延迟执行以确保DOM加载完成
setTimeout(translateButtons, 500);
setTimeout(translateButtons, 1500);
setTimeout(translateButtons, 3000);

// 监听DOM变化
const observer = new MutationObserver(translateButtons);
observer.observe(window.parent.document.body, { childList: true, subtree: true });
</script>
""", height=0)

st.title("🎮 Steam游戏同步到飞书多维表格")
st.markdown("将您的Steam游戏库信息同步到飞书多维表格中进行管理")

if "steam_connected" not in st.session_state:
    st.session_state.steam_connected = False
if "feishu_connected" not in st.session_state:
    st.session_state.feishu_connected = False
if "games_data" not in st.session_state:
    st.session_state.games_data = None
if "tables_list" not in st.session_state:
    st.session_state.tables_list = None
if "steam_id_stored" not in st.session_state:
    st.session_state.steam_id_stored = ""

app_data_str = local_storage.getItem("steam_feishu_app_data")
if app_data_str:
    try:
        st.session_state.app_data = json.loads(app_data_str)
    except:
        st.session_state.app_data = {"configs": {}, "current_config": "默认配置", "last_synced_table": {}}
elif "app_data" not in st.session_state or st.session_state.app_data is None:
    st.session_state.app_data = {"configs": {}, "current_config": "默认配置", "last_synced_table": {}}

app_data = st.session_state.app_data
all_configs = app_data.get("configs", {})
current_config_name = app_data.get("current_config", "默认配置")
last_synced_table = app_data.get("last_synced_table", {})

if current_config_name in all_configs:
    stored_config = all_configs[current_config_name]
else:
    stored_config = {}

stored_steam_api_key = stored_config.get("steam_api_key", "")
stored_steam_id = stored_config.get("steam_id", "")
stored_feishu_app_id = stored_config.get("feishu_app_id", "")
stored_feishu_app_secret = stored_config.get("feishu_app_secret", "")
stored_bitable_token = stored_config.get("bitable_app_token", "")

with st.sidebar:
    st.header("⚙️ 配置信息")
    
    config_names = list(all_configs.keys()) if all_configs else []
    if not config_names:
        config_names = ["默认配置"]
    if current_config_name not in config_names:
        config_names.insert(0, current_config_name)
    
    col_cfg1, col_cfg2 = st.columns([3, 1])
    with col_cfg1:
        selected_config = st.selectbox(
            "切换配置",
            options=config_names,
            index=config_names.index(current_config_name) if current_config_name in config_names else 0,
            key="config_selector"
        )
    with col_cfg2:
        if st.button("🔄", help="切换到选中的配置", key="switch_config_btn"):
            if selected_config != current_config_name:
                st.session_state.app_data["current_config"] = selected_config
                local_storage.setItem("steam_feishu_app_data", json.dumps(st.session_state.app_data))
                st.rerun()
    
    new_config_name = st.text_input("新配置名称", placeholder="输入新配置名称", key="new_config_name")
    
    if stored_steam_api_key or stored_feishu_app_secret:
        st.caption(f"🔒 当前配置: {current_config_name}")
    
    st.subheader("🎮 Steam配置")
    steam_api_key = st.text_input(
        "Steam API Key",
        value=stored_steam_api_key,
        type="password",
        help="在 https://steamcommunity.com/dev/apikey 获取"
    )
    steam_id = st.text_input(
        "Steam ID",
        value=stored_steam_id,
        help="您的Steam 64位ID或个人资料URL中的自定义ID"
    )
    
    if steam_id:
        st.session_state.steam_id_stored = steam_id
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("测试Steam连接", use_container_width=True):
            if steam_api_key and steam_id:
                with st.spinner("正在测试连接..."):
                    success, message = test_steam_api(steam_api_key, steam_id)
                    if success:
                        st.success(message)
                        st.session_state.steam_connected = True
                    else:
                        st.error(message)
                        st.session_state.steam_connected = False
            else:
                st.warning("请填写Steam API Key和Steam ID")
    
    st.divider()
    
    st.subheader("📊 飞书配置")
    feishu_app_id = st.text_input(
        "飞书 App ID",
        value=stored_feishu_app_id,
        help="在飞书开放平台创建应用后获取"
    )
    feishu_app_secret = st.text_input(
        "飞书 App Secret",
        value=stored_feishu_app_secret,
        type="password",
        help="应用的App Secret"
    )
    bitable_app_token = st.text_input(
        "多维表格 App Token",
        value=stored_bitable_token,
        help="多维表格URL中的token，例如：https://xxx.feishu.cn/base/xxxxx 中的xxxxx"
    )
    
    if st.button("测试飞书连接", use_container_width=True):
        if feishu_app_id and feishu_app_secret:
            with st.spinner("正在测试连接..."):
                success, message = test_feishu_api(feishu_app_id, feishu_app_secret)
                if success:
                    st.success(message)
                    st.session_state.feishu_connected = True
                    
                    if bitable_app_token:
                        success2, message2, tables = test_bitable_access(
                            feishu_app_id, feishu_app_secret, bitable_app_token
                        )
                        if success2:
                            st.success(message2)
                            st.session_state.tables_list = tables
                        else:
                            st.warning(message2)
                else:
                    st.error(message)
                    st.session_state.feishu_connected = False
        else:
            st.warning("请填写飞书App ID和App Secret")
    
    st.divider()
    
    if st.button("💾 保存配置", use_container_width=True, key="save_config_btn"):
        config = {
            "steam_api_key": steam_api_key if steam_api_key else "",
            "steam_id": steam_id if steam_id else "",
            "feishu_app_id": feishu_app_id if feishu_app_id else "",
            "feishu_app_secret": feishu_app_secret if feishu_app_secret else "",
            "bitable_app_token": bitable_app_token if bitable_app_token else ""
        }
        save_name = new_config_name if new_config_name else current_config_name
        st.session_state.app_data["configs"][save_name] = config
        st.session_state.app_data["current_config"] = save_name
        st.session_state["pending_save"] = True
        st.session_state["pending_save_name"] = save_name
    
    if st.session_state.get("pending_save"):
        local_storage.setItem("steam_feishu_app_data", json.dumps(st.session_state.app_data))
        st.success(f"配置「{st.session_state.get('pending_save_name', '')}」已保存！")
        st.session_state["pending_save"] = False
    
    col_del1, col_del2 = st.columns(2)
    with col_del1:
        if st.button("🗑️ 删除当前配置", use_container_width=True, key="delete_config_btn"):
            if current_config_name in st.session_state.app_data["configs"]:
                deleted_name = current_config_name
                del st.session_state.app_data["configs"][current_config_name]
                remaining = list(st.session_state.app_data["configs"].keys())
                st.session_state.app_data["current_config"] = remaining[0] if remaining else "默认配置"
                st.session_state["pending_delete"] = deleted_name
    
    if st.session_state.get("pending_delete"):
        local_storage.setItem("steam_feishu_app_data", json.dumps(st.session_state.app_data))
        st.success(f"配置「{st.session_state.get('pending_delete')}」已删除！")
        st.session_state["pending_delete"] = None
    
    with col_del2:
        if st.button("🗑️ 清除全部配置", use_container_width=True, key="clear_all_btn"):
            st.session_state.app_data = {"configs": {}, "current_config": "默认配置", "last_synced_table": {}}
            st.session_state["pending_clear"] = True
    
    if st.session_state.get("pending_clear"):
        local_storage.deleteItem("steam_feishu_app_data")
        st.success("全部配置已清除！")
        st.session_state["pending_clear"] = False

tab1, tab2, tab3 = st.tabs(["📋 获取游戏数据", "🔄 同步到飞书", "📖 使用说明"])

with tab1:
    st.header("获取Steam游戏数据")
    
    last_table_info = st.session_state.app_data.get("last_synced_table", {})
    last_table_name = last_table_info.get("table_name", "")
    last_table_id = last_table_info.get("table_id", "")
    
    if last_table_name and last_table_id:
        st.success(f"📌 上次同步的数据表: **{last_table_name}**")
        
        if st.button("🚀 一键同步（获取全部数据并同步到上次数据表）", type="primary", use_container_width=True):
            if not steam_api_key or not steam_id:
                st.error("请先在侧边栏配置Steam API Key和Steam ID")
            elif not feishu_app_id or not feishu_app_secret or not bitable_app_token:
                st.error("请先在侧边栏配置飞书应用信息和多维表格Token")
            else:
                try:
                    steam = SteamAPI(steam_api_key)
                    
                    with st.spinner("正在获取游戏列表..."):
                        games_data = steam.get_owned_games(steam_id)
                    
                    total_games = len(games_data.get("response", {}).get("games", []))
                    if total_games == 0:
                        st.warning("未找到任何游戏，请检查Steam ID是否正确，以及游戏库是否公开")
                    else:
                        st.info(f"发现 {total_games} 个游戏，正在获取详细信息...")
                        
                        progress_bar = st.progress(0)
                        status_text = st.empty()
                        
                        def update_progress(current, total):
                            progress_bar.progress(current / total)
                            status_text.text(f"获取游戏信息: {current}/{total}")
                        
                        formatted_games = steam.format_games_for_bitable(
                            games_data, steam_id, fetch_details=True, progress_callback=update_progress
                        )
                        
                        if formatted_games:
                            st.session_state.games_data = formatted_games
                            st.success(f"✅ 成功获取 {len(formatted_games)} 个游戏的全部信息！")
                            
                            status_text.text("正在同步到飞书...")
                            
                            feishu = FeishuBitableAPI(feishu_app_id, feishu_app_secret)
                            
                            def sync_progress(current, total, stage):
                                progress_bar.progress(min(current / max(total, 1), 1.0))
                                status_text.text(f"{stage}")
                            
                            inserted, updated, deleted, errors = feishu.sync_records_with_upsert(
                                bitable_app_token, 
                                last_table_id, 
                                formatted_games,
                                progress_callback=sync_progress
                            )
                            
                            if errors:
                                st.warning(f"部分操作有错误:\n" + "\n".join(errors[:5]))
                            
                            st.success(f"""
                            🎉 一键同步完成！
                            - 🆕 新增: {inserted} 条
                            - 🔄 更新: {updated} 条
                            - 🗑️ 删除: {deleted} 条
                            """)
                except Exception as e:
                    st.error(f"一键同步失败: {str(e)}")
        
        st.divider()
    
    st.info("💡 提示：快速获取仅包含基础信息；详细获取会逐个查询每款游戏的成就、评价和标签，耗时较长但信息完整。")
    
    if st.button("📦 获取全部数据（推荐）", type="primary", use_container_width=True):
        if not steam_api_key or not steam_id:
            st.error("请先在侧边栏配置Steam API Key和Steam ID")
        else:
            try:
                steam = SteamAPI(steam_api_key)
                
                with st.spinner("正在获取游戏列表..."):
                    games_data = steam.get_owned_games(steam_id)
                
                total_games = len(games_data.get("response", {}).get("games", []))
                if total_games == 0:
                    st.warning("未找到任何游戏，请检查Steam ID是否正确，以及游戏库是否公开")
                else:
                    st.info(f"发现 {total_games} 个游戏，正在获取详细信息（成就、评价、标签）...")
                    
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    def update_progress(current, total):
                        progress_bar.progress(current / total)
                        status_text.text(f"正在处理: {current}/{total}")
                    
                    formatted_games = steam.format_games_for_bitable(
                        games_data, steam_id, fetch_details=True, progress_callback=update_progress
                    )
                    
                    if formatted_games:
                        st.session_state.games_data = formatted_games
                        st.success(f"成功获取 {len(formatted_games)} 个游戏的全部信息！")
            except Exception as e:
                st.error(f"获取游戏数据失败: {str(e)}")
    
    st.divider()
    st.caption("或者分步获取：")
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔍 快速获取游戏列表", use_container_width=True):
            if not steam_api_key or not steam_id:
                st.error("请先在侧边栏配置Steam API Key和Steam ID")
            else:
                with st.spinner("正在获取游戏数据..."):
                    try:
                        steam = SteamAPI(steam_api_key)
                        games_data = steam.get_owned_games(steam_id)
                        formatted_games = steam.format_games_basic(games_data)
                        
                        if formatted_games:
                            st.session_state.games_data = formatted_games
                            st.success(f"成功获取 {len(formatted_games)} 个游戏的基础信息！")
                        else:
                            st.warning("未找到任何游戏，请检查Steam ID是否正确，以及游戏库是否公开")
                    except Exception as e:
                        st.error(f"获取游戏数据失败: {str(e)}")
    
    with col2:
        if st.button("📊 获取详细信息（含成就/评价/标签）", use_container_width=True):
            if not steam_api_key or not steam_id:
                st.error("请先在侧边栏配置Steam API Key和Steam ID")
            else:
                try:
                    steam = SteamAPI(steam_api_key)
                    games_data = steam.get_owned_games(steam_id)
                    games_list = games_data.get("response", {}).get("games", [])
                    
                    if not games_list:
                        st.warning("未找到任何游戏")
                    else:
                        progress_bar = st.progress(0)
                        status_text = st.empty()
                        
                        def update_progress(current, total):
                            progress_bar.progress(current / total)
                            status_text.text(f"正在获取详细信息: {current}/{total}")
                        
                        formatted_games = steam.format_games_for_bitable(
                            games_data, 
                            steam_id, 
                            fetch_details=True,
                            progress_callback=update_progress
                        )
                        
                        st.session_state.games_data = formatted_games
                        st.success(f"成功获取 {len(formatted_games)} 个游戏的详细信息！")
                except Exception as e:
                    st.error(f"获取游戏数据失败: {str(e)}")
    
    if st.session_state.games_data:
        st.subheader(f"共 {len(st.session_state.games_data)} 个游戏")
        
        display_data = []
        for game in st.session_state.games_data:
            last_played_ts = game.get("最后游玩时间", 0)
            if isinstance(last_played_ts, (int, float)) and last_played_ts > 0:
                last_played_str = datetime.fromtimestamp(last_played_ts).strftime("%Y-%m-%d %H:%M")
            else:
                last_played_str = "从未游玩"
            
            tags = game.get("游戏标签", [])
            tags_str = ", ".join(tags) if tags else ""
            
            display_game = {
                "游戏名称": game.get("游戏名称", ""),
                "封面预览": game.get("封面", {}).get("link", "") if isinstance(game.get("封面"), dict) else "",
                "总游戏时长(小时)": game.get("总游戏时长(小时)", 0),
                "最近两周(小时)": game.get("最近两周游戏时长(小时)", 0),
                "最后游玩时间": last_played_str,
                "成就进度": game.get("成就进度", ""),
                "评价": game.get("评价", ""),
                "游戏标签": tags_str
            }
            display_data.append(display_game)
        
        df = pd.DataFrame(display_data)
        
        col1, col2, col3 = st.columns(3)
        with col1:
            total_hours = df["总游戏时长(小时)"].sum()
            st.metric("总游戏时长", f"{total_hours:.1f} 小时")
        with col2:
            played_games = len(df[df["总游戏时长(小时)"] > 0])
            st.metric("已游玩游戏", f"{played_games} 个")
        with col3:
            recent_hours = df["最近两周(小时)"].sum()
            st.metric("最近两周游戏时长", f"{recent_hours:.1f} 小时")
        
        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "游戏名称": st.column_config.TextColumn("游戏名称", width="medium"),
                "封面预览": st.column_config.ImageColumn("封面", width="small"),
                "总游戏时长(小时)": st.column_config.NumberColumn("总时长(小时)", format="%.1f"),
                "最近两周(小时)": st.column_config.NumberColumn("近两周(小时)", format="%.1f"),
                "最后游玩时间": st.column_config.TextColumn("最后游玩"),
                "成就进度": st.column_config.TextColumn("成就进度"),
                "评价": st.column_config.TextColumn("Steam评价", width="large"),
                "游戏标签": st.column_config.TextColumn("游戏标签", width="medium")
            }
        )

with tab2:
    st.header("同步到飞书多维表格")
    
    if not st.session_state.games_data:
        st.info("请先在「获取游戏数据」标签页获取Steam游戏数据")
    elif not feishu_app_id or not feishu_app_secret or not bitable_app_token:
        st.info("请先在侧边栏配置飞书应用信息和多维表格Token")
    else:
        st.subheader("选择目标数据表")
        
        st.warning("⚠️ 同步时会上传游戏封面图片并处理标签，游戏数量较多时可能需要较长时间。")
        
        sync_mode = st.radio(
            "同步方式",
            ["创建新数据表", "同步到现有数据表（增量更新）"],
            horizontal=True
        )
        
        if sync_mode == "创建新数据表":
            new_table_name = st.text_input("新数据表名称", value="Steam游戏库")
            
            if st.button("📤 创建并同步", type="primary", use_container_width=True):
                try:
                    feishu = FeishuBitableAPI(feishu_app_id, feishu_app_secret)
                    
                    with st.spinner("正在创建数据表..."):
                        fields = get_default_game_fields()
                        result = feishu.create_table(bitable_app_token, new_table_name, fields)
                        
                        if result.get("code") != 0:
                            st.error(f"创建数据表失败: {result.get('msg')}")
                        else:
                            table_id = result["data"]["table_id"]
                            st.success(f"数据表创建成功！")
                            
                            games = st.session_state.games_data
                            
                            progress_bar = st.progress(0)
                            status_text = st.empty()
                            
                            def sync_progress(current, total, stage):
                                progress_bar.progress(current / total)
                                status_text.text(f"{stage} {current}/{total}")
                            
                            result = feishu.batch_create_records_with_attachments(
                                bitable_app_token, 
                                table_id, 
                                games,
                                progress_callback=sync_progress
                            )
                            
                            if result.get("code") != 0:
                                st.error(f"同步失败: {result.get('msg')}")
                            else:
                                synced_count = len(result.get("data", {}).get("records", []))
                                st.session_state.app_data["last_synced_table"] = {
                                    "table_id": table_id,
                                    "table_name": new_table_name
                                }
                                local_storage.setItem("steam_feishu_app_data", json.dumps(st.session_state.app_data))
                                st.success(f"🎉 同步完成！共同步 {synced_count} 条游戏记录到飞书多维表格")
                except Exception as e:
                    st.error(f"同步失败: {str(e)}")
        
        else:
            if st.button("刷新数据表列表"):
                with st.spinner("正在获取数据表列表..."):
                    success, message, tables = test_bitable_access(
                        feishu_app_id, feishu_app_secret, bitable_app_token
                    )
                    if success:
                        st.session_state.tables_list = tables
                        st.success(message)
                    else:
                        st.error(message)
            
            if st.session_state.tables_list:
                table_options = {t["name"]: t["table_id"] for t in st.session_state.tables_list}
                table_names = list(table_options.keys())
                
                default_idx = 0
                if last_synced_table.get("table_name") in table_names:
                    default_idx = table_names.index(last_synced_table.get("table_name"))
                
                selected_table_name = st.selectbox("选择数据表", options=table_names, index=default_idx)
                selected_table_id = table_options.get(selected_table_name, "")
                
                if last_synced_table.get("table_name") == selected_table_name:
                    st.caption(f"📌 上次同步的数据表")
                
                st.info("""
                **增量同步说明**：
                - 🆕 **新增**：Steam库中有但表格中没有的游戏会被添加
                - 🔄 **更新**：已存在的游戏会更新其游戏时长、成就等信息
                - 🗑️ **删除**：表格中有但Steam库中已移除的游戏会被删除
                
                同步以「游戏名称」作为唯一标识进行匹配。
                """)
                
                if st.button("📤 增量同步到选中的数据表", type="primary", use_container_width=True):
                    try:
                        feishu = FeishuBitableAPI(feishu_app_id, feishu_app_secret)
                        
                        games = st.session_state.games_data
                        
                        progress_bar = st.progress(0)
                        status_text = st.empty()
                        
                        def sync_progress(current, total, stage):
                            progress_bar.progress(min(current / max(total, 1), 1.0))
                            status_text.text(f"{stage}")
                        
                        status_text.text("正在分析现有数据...")
                        
                        inserted, updated, deleted, errors = feishu.sync_records_with_upsert(
                            bitable_app_token, 
                            selected_table_id, 
                            games,
                            progress_callback=sync_progress
                        )
                        
                        if errors:
                            st.warning(f"部分操作有错误:\n" + "\n".join(errors[:5]))
                        
                        st.session_state.app_data["last_synced_table"] = {
                            "table_id": selected_table_id,
                            "table_name": selected_table_name
                        }
                        local_storage.setItem("steam_feishu_app_data", json.dumps(st.session_state.app_data))
                        
                        st.success(f"""
                        🎉 增量同步完成！
                        - 🆕 新增: {inserted} 条
                        - 🔄 更新: {updated} 条
                        - 🗑️ 删除: {deleted} 条
                        """)
                    except Exception as e:
                        st.error(f"同步失败: {str(e)}")
            else:
                st.info("请点击「刷新数据表列表」获取可用的数据表")

with tab3:
    st.header("使用说明")
    
    st.subheader("1️⃣ 获取Steam API Key")
    st.markdown("""
    1. 访问 [Steam Web API Key](https://steamcommunity.com/dev/apikey)
    2. 登录您的Steam账号
    3. 填写域名（可以填写任意域名，如 `localhost`）
    4. 点击「注册」获取API Key
    """)
    
    st.subheader("2️⃣ 获取Steam ID")
    st.markdown("""
    您的Steam 64位ID可以通过以下方式获取：
    1. 访问您的Steam个人资料页面
    2. 查看URL，如果是数字形式（如 `76561198xxxxx`）则直接使用
    3. 如果是自定义URL，可以使用 [SteamID.io](https://steamid.io/) 查询
    
    **注意**: 请确保您的Steam游戏库设置为公开，否则无法获取游戏数据
    """)
    
    st.subheader("3️⃣ 创建飞书应用并配置权限")
    st.markdown("""
    **第一步：创建应用**
    1. 访问 [飞书开放平台](https://open.feishu.cn/)
    2. 点击「创建应用」→ 选择「企业自建应用」
    3. 填写应用名称和描述，创建应用
    4. 在「凭证与基础信息」页面获取 **App ID** 和 **App Secret**
    
    **第二步：配置应用权限**
    1. 进入应用 → 点击左侧「权限管理」
    2. 搜索并开通以下权限：
       - `bitable:app` - 查看、评论和编辑多维表格（**必需**）
       - `drive:file:upload` - 上传文件（**封面图片需要**）
    3. 点击「批量开通」确认权限
    
    **第三步：发布应用版本**
    1. 进入「版本管理与发布」
    2. 点击「创建版本」
    3. 填写版本号和更新说明
    4. 提交审核（企业管理员审批）
    5. 审批通过后，应用即可使用
    
    **第四步：授权应用访问多维表格**
    1. 打开您的飞书多维表格
    2. 点击右上角「...」更多菜单
    3. 选择「更多」→「添加文档应用」
    4. 搜索您创建的应用名称
    5. 选择权限为「可编辑」并确认添加
    
    ⚠️ **常见问题**：
    - 403 Forbidden 错误：通常是应用未被授权访问多维表格，请完成第四步
    - 权限不足：请检查应用权限是否已开通并发布
    - 封面图片无法上传：请确保已开通 `drive:file:upload` 权限
    """)
    
    st.subheader("4️⃣ 获取多维表格Token")
    st.markdown("""
    1. 打开您要同步数据的飞书多维表格
    2. 查看浏览器地址栏URL，格式类似：
       - `https://xxx.feishu.cn/base/JUx8bH77Rafnr2skA7YczIU7nnb`
    3. URL中 `/base/` 后面的字符串就是 **App Token**
       - 例如上面URL中的 `JUx8bH77Rafnr2skA7YczIU7nnb`
    4. 复制这个Token填入侧边栏配置
    """)
    
    st.subheader("5️⃣ 同步数据")
    st.markdown("""
    1. 在侧边栏填写所有配置信息
    2. 点击「测试Steam连接」和「测试飞书连接」验证配置
    3. 在「获取游戏数据」标签页选择获取方式：
       - **快速获取**：仅获取基础游戏信息，速度快
       - **详细获取**：包含成就进度、Steam商店评价和游戏标签，耗时较长
    4. 在「同步到飞书」标签页选择同步方式：
       - **创建新数据表**：创建全新的表格并导入所有数据
       - **同步到现有数据表**：增量更新，自动进行新增、更新、删除操作
    """)
    
    st.divider()
    
    st.subheader("📊 同步的数据字段")
    st.markdown("""
    | 字段名 | 类型 | 说明 |
    |--------|------|------|
    | 游戏名称 | 文本 | 游戏的名称（作为唯一标识） |
    | 封面 | 附件 | 游戏封面图片 |
    | 总游戏时长(小时) | 数字 | 累计游戏时间 |
    | 最近两周游戏时长(小时) | 数字 | 最近14天的游戏时间 |
    | 最后游玩时间 | 日期 | 最后一次游玩的时间 |
    | 成就进度 | 文本 | 已获得成就/总成就数（百分比） |
    | 评价 | 单选 | Steam商店评价（如"特别好评"） |
    | 游戏标签 | 多选 | 游戏类型标签（如"动作"、"冒险"） |
    """)
