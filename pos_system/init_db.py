from app import app, db, User, Category, Branch
from werkzeug.security import generate_password_hash
import os

db_path = '/home/ibrahimsayed379/pos_system/pos.db'

if os.path.exists(db_path):
    os.remove(db_path)
    print("✅ تم حذف قاعدة البيانات القديمة")

with app.app_context():
    db.create_all()
    print("✅ تم إنشاء الجداول!")

    # إنشاء الفروع
    branches = [
        Branch(name='الفرع الرئيسي', address='القاهرة', phone='01000000000'),
        Branch(name='فرع العباسية', address='العباسية', phone='01111111111'),
        Branch(name='فرع مدينة نصر', address='مدينة نصر', phone='01222222222')
    ]
    for branch in branches:
        db.session.add(branch)
    db.session.commit()
    print("✅ تم إنشاء الفروع")

    # إنشاء المستخدم الافتراضي
    if not User.query.filter_by(username='admin').first():
        admin = User(
            username='admin',
            email='admin@store.com',
            password_hash=generate_password_hash('admin123'),
            is_admin=True,
            branch_id=1
        )
        db.session.add(admin)
        print("✅ تم إنشاء المستخدم admin")

    # إنشاء الفئات
    for name in ['ملابس رجالي', 'ملابس حريمي', 'ملابس أطفال', 'إكسسوارات']:
        if not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name))
            print(f"✅ تم إنشاء الفئة: {name}")

    db.session.commit()
    print("🎉 تم الانتهاء بنجاح!")