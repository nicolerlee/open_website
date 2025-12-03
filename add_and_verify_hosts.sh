#!/bin/bash

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CONFIG_FILE="$SCRIPT_DIR/config.ini"

# 读取配置文件
if [ ! -f "$CONFIG_FILE" ]; then
    echo "错误: 找不到配置文件 $CONFIG_FILE"
    exit 1
fi

# 从配置文件读取参数（使用 Python 解析 INI）
TARGET_IP=$(python3 -c "import configparser; c=configparser.ConfigParser(); c.read('$CONFIG_FILE', encoding='utf-8'); print(c.get('settings', 'target_ip', fallback='8.130.164.90'))" 2>/dev/null)
TESTLINK_FILE=$(python3 -c "import configparser; c=configparser.ConfigParser(); c.read('$CONFIG_FILE', encoding='utf-8'); print(c.get('settings', 'testlink_file', fallback='testlink.txt'))" 2>/dev/null)

# 如果 Python 解析失败，使用默认值
if [ -z "$TARGET_IP" ]; then
    TARGET_IP="8.130.164.90"
fi
if [ -z "$TESTLINK_FILE" ]; then
    TESTLINK_FILE="testlink.txt"
fi

# 检查 testlink 文件是否存在
TESTLINK_PATH="$SCRIPT_DIR/$TESTLINK_FILE"
if [ ! -f "$TESTLINK_PATH" ]; then
    echo "错误: 找不到文件 $TESTLINK_PATH"
    exit 1
fi

# 提取所有域名（保持 testlink.txt 中的顺序，去重但保留第一次出现的顺序）
DOMAINS=$(cd "$SCRIPT_DIR" && sed -n 's|https://\([^/]*\).*|\1|p' "$TESTLINK_FILE" | awk '!seen[$0]++')

echo "正在更新 /etc/hosts..."
echo "目标 IP: $TARGET_IP"
echo ""

# 创建临时文件，删除旧的域名条目
sudo sed -i.bak '/novel.*funshion\.tv\|novel.*xmclk\.com\|novel.*fun\.tv/d' /etc/hosts

# 添加新的域名条目
echo "" | sudo tee -a /etc/hosts
echo "# Novel domains from $TESTLINK_FILE - Added $(date)" | sudo tee -a /etc/hosts
echo "$TARGET_IP $(echo $DOMAINS | tr '\n' ' ')" | sudo tee -a /etc/hosts

# 刷新 DNS 缓存（macOS）
echo ""
echo "正在刷新 DNS 缓存..."
sudo dscacheutil -flushcache
sudo killall -HUP mDNSResponder 2>/dev/null
echo "DNS 缓存已刷新"
sleep 1

# 逐个 ping 验证
echo ""
echo "开始逐个 ping 验证域名解析..."
echo "=========================================="

SUCCESS_COUNT=0
FAIL_COUNT=0

for domain in $DOMAINS; do
    # 使用 ping 命令解析域名（ping 会优先读取 /etc/hosts）
    PING_RESULT=$(ping -c 1 -W 1 "$domain" 2>/dev/null | grep "PING" | sed -n 's/.*(\([0-9.]*\)).*/\1/p')
    
    if [ -n "$PING_RESULT" ]; then
        if [ "$PING_RESULT" = "$TARGET_IP" ]; then
            echo "✓ $domain -> $PING_RESULT (正确)"
            ((SUCCESS_COUNT++))
        else
            echo "✗ $domain -> $PING_RESULT (错误，期望: $TARGET_IP)"
            ((FAIL_COUNT++))
        fi
    else
        echo "✗ $domain -> 无法解析"
        ((FAIL_COUNT++))
    fi
done

echo "=========================================="
echo "验证完成: 成功 $SUCCESS_COUNT 个, 失败 $FAIL_COUNT 个"
