"""
JXSpace采购管理系统 - 邮箱发送模块
从 PyQt5 app.py 中提取的 QQ 邮箱发送代码
"""
import os
import smtplib
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# ===== QQ 邮箱配置（从原 PyQt5 app.py 提取） =====
SMTP_HOST = "smtp.qq.com"
SMTP_PORT = 587  # TLS
SMTP_USER = "2787326121@qq.com"
SMTP_PASS = "nfjrsfsqiorkdega"  # 授权码
DEFAULT_FROM = "2787326121@qq.com"
DEFAULT_TO = "2787326121@qq.com"

APP_NAME = "JXSpace管理系统"


def send_email(
    to_addr: str,
    subject: str = None,
    body: str = "",
    attachment_paths: list = None,
) -> tuple[bool, str]:
    """发送邮件（复用原 PyQt5 EmailWorker 逻辑）

    Args:
        to_addr: 收件人邮箱
        subject: 邮件主题
        body: 邮件正文
        attachment_paths: 附件路径列表

    Returns:
        (success: bool, message: str)
    """
    try:
        msg = MIMEMultipart()
        msg["From"] = SMTP_USER
        msg["To"] = to_addr
        msg["Subject"] = subject or f"[{APP_NAME}] 用户反馈"
        msg.attach(MIMEText(body, "plain", "utf-8"))

        for fp in (attachment_paths or []):
            if not os.path.exists(fp):
                continue
            with open(fp, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
                encoders.encode_base64(part)
                fn = os.path.basename(fp)
                part.add_header("Content-Disposition", f'attachment; filename="{fn}"')
                msg.attach(part)

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as s:
            s.starttls()
            s.login(SMTP_USER, SMTP_PASS)
            s.send_message(msg)

        return True, "邮件已发送"
    except smtplib.SMTPAuthenticationError:
        return False, "邮箱认证失败，请检查授权码"
    except smtplib.SMTPRecipientsRefused:
        return False, "收件人地址被拒"
    except smtplib.SMTPException as e:
        return False, f"SMTP 错误: {e}"
    except OSError as e:
        return False, f"网络错误: {e}"
    except Exception as e:
        return False, f"发送异常: {e}"
