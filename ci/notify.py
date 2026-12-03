"""python ci/notify.py <chat_id> <text>   (sends a Telegram message; token from TELEGRAM_TOKEN)"""
import os
import sys
import urllib.parse
import urllib.request

tok = os.environ["TELEGRAM_TOKEN"]
data = urllib.parse.urlencode({"chat_id": sys.argv[1], "text": sys.argv[2], "disable_web_page_preview": "true"}).encode()
urllib.request.urlopen(urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % tok, data=data), timeout=60)
