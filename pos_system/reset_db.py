import os
db_path = '/home/ibrahimsayed379/pos_system/pos.db'

if os.path.exists(db_path):
    os.remove(db_path)
    print("✅ تم حذف قاعدة البيانات")
else:
    print("⚠️ قاعدة البيانات مش موجودة")

# تشغيل init_db.py
exec(open('/home/ibrahimsayed379/pos_system/init_db.py').read())