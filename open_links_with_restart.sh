#!/bin/bash

# 在外部浏览器中打开链接，每轮结束后关闭浏览器并重新打开
# 循环访问 testlink.txt 中的所有链接，每个链接等待5秒，重复5轮

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TARGET_IP="8.130.164.90"
LOOPS=5
WAIT_TIME=5
BROWSER="Google Chrome"  # 可以根据需要改为 "Safari" 或其他浏览器

# 读取所有链接
LINKS=()
while IFS= read -r line; do
    [[ -n "$line" ]] && LINKS+=("$line")
done < "$SCRIPT_DIR/testlink.txt"

echo "=========================================="
echo "在外部浏览器中访问链接（每轮重启浏览器）"
echo "目标 IP: $TARGET_IP"
echo "循环次数: $LOOPS"
echo "链接数量: ${#LINKS[@]}"
echo "每个链接等待: ${WAIT_TIME}秒"
echo "浏览器: $BROWSER"
echo "=========================================="
echo ""
echo "提示：请在浏览器开发者工具 (F12) 的 Network 面板中查看 Remote Address"
echo "验证 Remote Address 是否为 $TARGET_IP"
echo ""
echo "3秒后开始..."
sleep 3

# 循环访问
for ((loop=1; loop<=LOOPS; loop++)); do
    echo ""
    echo "=========================================="
    echo "第 $loop 轮 (共 $LOOPS 轮)"
    echo "=========================================="
    
    # 关闭浏览器（如果正在运行）
    echo "关闭浏览器..."
    killall "$BROWSER" 2>/dev/null
    sleep 1
    
    # 打开浏览器
    echo "打开浏览器: $BROWSER"
    open -a "$BROWSER"
    sleep 2  # 等待浏览器启动
    
    # 访问所有链接
    for ((i=0; i<${#LINKS[@]}; i++)); do
        url="${LINKS[$i]}"
        domain=$(echo "$url" | sed -E 's|https?://([^/]+).*|\1|')
        
        echo ""
        echo "[循环 $loop/$LOOPS] [$((i+1))/${#LINKS[@]}] 访问: $domain"
        
        # 在浏览器当前标签页中打开链接（使用 AppleScript）
        if [ "$BROWSER" = "Google Chrome" ]; then
            osascript -e "tell application \"Google Chrome\"
                if (count of windows) = 0 then
                    make new window
                end if
                set URL of active tab of front window to \"$url\"
                activate
            end tell" 2>/dev/null
        elif [ "$BROWSER" = "Safari" ]; then
            osascript -e "tell application \"Safari\"
                if (count of windows) = 0 then
                    make new window
                end if
                set URL of current tab of front window to \"$url\"
                activate
            end tell" 2>/dev/null
        else
            # 如果无法使用 AppleScript，回退到 open 命令
            open "$url"
        fi
        
        # 使用 curl 检查页面是否加载成功，最多等待5秒
        echo "  检查页面加载状态..."
        start_time=$(date +%s)
        loaded=false
        
        for ((check=0; check<10; check++)); do
            # 使用 curl 检查页面是否可访问（只检查 HTTP 状态码，不下载内容）
            http_code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 2 --connect-timeout 2 "$url" 2>/dev/null)
            
            if [ "$http_code" = "200" ] || [ "$http_code" = "301" ] || [ "$http_code" = "302" ]; then
                elapsed=$(($(date +%s) - start_time))
                echo "  ✓ 页面已加载 (HTTP $http_code, 耗时: ${elapsed}秒)"
                loaded=true
                break
            fi
            
            # 等待0.5秒后再次检查
            sleep 0.5
        done
        
        if [ "$loaded" = false ]; then
            elapsed=$(($(date +%s) - start_time))
            echo "  ⚠ 页面可能未完全加载，继续等待剩余时间..."
            # 如果5秒内还没加载完成，等待剩余时间
            remaining=$((WAIT_TIME - elapsed))
            if [ $remaining -gt 0 ]; then
                sleep $remaining
            fi
        else
            # 如果提前加载完成，等待剩余时间确保页面完全渲染
            elapsed=$(($(date +%s) - start_time))
            remaining=$((WAIT_TIME - elapsed))
            if [ $remaining -gt 0 ]; then
                echo "  等待 ${remaining} 秒确保页面完全渲染..."
                sleep $remaining
            fi
        fi
        
        # 等待5秒后截图浏览器窗口
        echo "  等待5秒后截图浏览器窗口..."
        sleep 5
        
        # 创建截图目录
        SCREENSHOT_DIR="$SCRIPT_DIR/screenshots"
        mkdir -p "$SCREENSHOT_DIR"
        
        # 生成截图文件名（包含循环轮次、链接序号和域名）
        timestamp=$(date +%Y%m%d_%H%M%S)
        safe_domain=$(echo "$domain" | sed 's/[^a-zA-Z0-9._-]/-/g')
        screenshot_file="$SCREENSHOT_DIR/loop${loop}_${i}_${safe_domain}_${timestamp}.png"
        
        # 激活浏览器窗口
        echo "  激活浏览器窗口..."
        osascript -e "tell application \"$BROWSER\" to activate" 2>/dev/null
        sleep 1  # 增加等待时间确保窗口激活
        
        # 获取浏览器窗口区域信息
        WINDOW_BOUNDS=$(osascript -e "tell application \"$BROWSER\"
            if (count of windows) > 0 then
                set bounds to bounds of front window
                return (item 1 of bounds) & \",\" & (item 2 of bounds) & \",\" & (item 3 of bounds) & \",\" & (item 4 of bounds)
            end if
        end tell" 2>/dev/null)
        
        if [ -n "$WINDOW_BOUNDS" ] && [ "$WINDOW_BOUNDS" != "" ]; then
            echo "  获取到窗口区域: $WINDOW_BOUNDS"
            # 使用 -R 参数截取指定区域
            screencapture -R "$WINDOW_BOUNDS" "$screenshot_file" 2>/dev/null
            
            if [ -f "$screenshot_file" ] && [ -s "$screenshot_file" ]; then
                echo "  ✓ 浏览器窗口截图已保存: $screenshot_file"
            else
                echo "  ⚠ 区域截图失败，尝试使用窗口名称截图..."
                # 使用窗口名称截图（更可靠的方法）
                screencapture -w "$screenshot_file" 2>/dev/null &
                CAPTURE_PID=$!
                sleep 0.5
                # 点击浏览器窗口确保选中
                osascript -e "tell application \"$BROWSER\" to activate" 2>/dev/null
                wait $CAPTURE_PID
                
                if [ -f "$screenshot_file" ] && [ -s "$screenshot_file" ]; then
                    echo "  ✓ 浏览器窗口截图已保存: $screenshot_file"
                else
                    echo "  ⚠ 截图失败，跳过此次截图"
                    rm -f "$screenshot_file" 2>/dev/null
                fi
            fi
        else
            echo "  ⚠ 无法获取窗口区域，尝试交互式窗口截图..."
            # 使用交互式窗口截图
            screencapture -w "$screenshot_file" 2>/dev/null &
            CAPTURE_PID=$!
            sleep 0.5
            # 激活浏览器窗口
            osascript -e "tell application \"$BROWSER\" to activate" 2>/dev/null
            wait $CAPTURE_PID
            
            if [ -f "$screenshot_file" ] && [ -s "$screenshot_file" ]; then
                echo "  ✓ 浏览器窗口截图已保存: $screenshot_file"
            else
                echo "  ⚠ 截图失败，跳过此次截图"
                rm -f "$screenshot_file" 2>/dev/null
            fi
        fi
        
    done
    
    echo ""
    echo "第 $loop 轮完成"
    
    if [ $loop -lt $LOOPS ]; then
        echo "关闭浏览器，准备开始第 $((loop+1)) 轮..."
        killall "$BROWSER" 2>/dev/null
        sleep 2
    else
        echo "所有轮次完成，保持浏览器打开以便查看结果"
    fi
done

echo ""
echo "=========================================="
echo "所有测试完成！"
echo "=========================================="

