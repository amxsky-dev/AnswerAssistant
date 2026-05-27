import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from app.extensions import db
from app.models import User

def add_admin():
    app = create_app()
    with app.app_context():
        # 1. 检查是否已存在同名账号
        admin_username = "admin"
        admin_email = "2190016195@qq.com"
        admin_password = "123456" 

        existing_user = User.query.filter_by(username=admin_username).first()
        if existing_user:
            print(f"⚠️ 用户 {admin_username} 已存在，正在将其提升为管理员...")
            existing_user.is_admin = True
        else:
            print(f"🚀 正在创建新管理员账号: {admin_username}...")
            new_admin = User(
                username=admin_username,
                email=admin_email,
                is_admin=True
            )
            new_admin.set_password(admin_password)
            db.session.add(new_admin)
        
        db.session.commit()
        print(f"✅ 管理员账号已就绪！")
        print(f"用户名: {admin_username}")
        print(f"密码: {admin_password}")

if __name__ == "__main__":
    add_admin()
