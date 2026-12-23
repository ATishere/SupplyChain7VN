"""Tác vụ định kỳ, chạy bằng lịch của hệ điều hành hoặc dịch vụ hosting:

    python jobs.py purge-tokens     # xóa token thu hồi đã hết hạn
"""
import sys

from dotenv import load_dotenv

from db import get_connection


def purge_tokens():
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM revoked_token WHERE expires_at < UTC_TIMESTAMP()")
        removed = cursor.rowcount
        conn.commit()
        return removed
    finally:
        cursor.close()
        conn.close()


JOBS = {'purge-tokens': purge_tokens}

if __name__ == '__main__':
    load_dotenv()
    if len(sys.argv) != 2 or sys.argv[1] not in JOBS:
        raise SystemExit('Dùng: python jobs.py ' + '|'.join(JOBS))
    print(JOBS[sys.argv[1]]())
