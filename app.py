#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Enhanced Educational Bot - نظام البوت التعليمي المحسّن
@version 3.0 - Enhanced Version with all requested features
"""

from flask import Flask, render_template, request, jsonify, session, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import os
import json
import sqlite3
import hashlib
import time
import uuid
import requests
from datetime import datetime, timedelta
import logging
import re

# إعداد التطبيق
app = Flask(__name__)
# التحقق من متغيرات البيئة الأمنية
if os.environ.get('FLASK_ENV') == 'production':
    if not os.environ.get('SECRET_KEY') or os.environ.get('SECRET_KEY') == 'enhanced-dev-key-change-in-production':
        raise ValueError("SECRET_KEY must be set to a secure value in production!")
    if not os.environ.get('ADMIN_PASSWORD') or os.environ.get('ADMIN_PASSWORD') == 'admin123':
        logger.warning("⚠️  Default admin password detected in production! Please set ADMIN_PASSWORD environment variable.")

app.secret_key = os.environ.get('SECRET_KEY', 'enhanced-dev-key-change-in-production')

# إعدادات الجلسة الآمنة
app.config.update(
    SESSION_COOKIE_SECURE=os.environ.get('FLASK_ENV') == 'production',
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    MAX_CONTENT_LENGTH=16 * 1024 * 1024  # 16MB max file size
)

# تمكين CORS - إعداد محسّن للتطابق مع نطاقات Replit الصحيحة
allowed_origins = [
    # أنماط Replit الجديدة مع دعم النطاقات الفرعية المتعددة
    re.compile(r"^https://([a-zA-Z0-9-]+\.)*replit\.dev$"),
    re.compile(r"^https://([a-zA-Z0-9-]+\.)*repl\.co$"),
    # أنماط localhost للتطوير المحلي  
    re.compile(r"^http://localhost:\d+$"),
    re.compile(r"^https://localhost:\d+$"),
    # السماح بـ * للتطوير (غير آمن للإنتاج)
    "*"  if os.environ.get('FLASK_ENV') == 'development' else None
]

# إزالة القيم الفارغة
allowed_origins = [origin for origin in allowed_origins if origin is not None]

# إضافة نطاقات إضافية من متغيرات البيئة
if os.environ.get('REPLIT_DOMAINS'):
    additional_domains = [d.strip() for d in os.environ.get('REPLIT_DOMAINS').split(',') if d.strip()]
    allowed_origins.extend(additional_domains)

# تطبيق إعدادات CORS
CORS(app, 
     origins=allowed_origins,
     supports_credentials=True,
     allow_headers=['Content-Type', 'Authorization', 'X-Requested-With'],
     methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
     expose_headers=['Content-Type'],
     max_age=3600)

# إعداد السجلات
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# إعدادات قاعدة البيانات
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, 'database', 'educational_bot.db')

# إعدادات Gemini AI
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', 'your-gemini-api-key-here')
gemini_model = None

# محاولة تهيئة Gemini إذا كان متاحاً
try:
    if GEMINI_API_KEY != 'your-gemini-api-key-here':
        import google.generativeai as genai
        genai.configure(api_key=GEMINI_API_KEY)
        gemini_model = genai.GenerativeModel('gemini-pro')
        logger.info("تم تهيئة Gemini بنجاح")
    else:
        logger.warning("مفتاح Gemini غير مُعرّف")
except ImportError:
    logger.warning("مكتبة google-generativeai غير مُثبّتة")
except Exception as e:
    logger.warning(f"فشل في تهيئة Gemini: {e}")

# إعدادات الملفات المرفوعة
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'doc', 'docx', 'rtf'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def init_database():
    """تهيئة قاعدة البيانات مع الجداول المحسّنة"""
    try:
        os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()

            # جدول إعدادات المدير
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS admin_settings (
                    id INTEGER PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login TIMESTAMP
                )
            """)

            # جدول الفرق - فارغ كما طُلب
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS grades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # جدول الفصول الدراسية - فارغ كما طُلب
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS semesters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # جدول الأقسام - فارغ ومرتبط بالفرق
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS departments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    grade_id INTEGER NOT NULL,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (grade_id) REFERENCES grades (id) ON DELETE CASCADE,
                    UNIQUE (name, grade_id)
                )
            """)

            # جدول المواد - مرتبط بالأقسام
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS subjects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    department_id INTEGER NOT NULL,
                    semester_id INTEGER,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (department_id) REFERENCES departments (id) ON DELETE CASCADE,
                    FOREIGN KEY (semester_id) REFERENCES semesters (id) ON DELETE SET NULL,
                    UNIQUE (name, department_id, semester_id)
                )
            """)

            # جدول الملفات والمحتوى التعليمي
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS educational_content (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    subject_id INTEGER,
                    file_path TEXT,
                    content_type TEXT DEFAULT 'text',
                    keywords TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (subject_id) REFERENCES subjects (id) ON DELETE CASCADE
                )
            """)

            # جدول المستخدمين - تحسين لتسجيل الأسماء
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # جدول محادثات المستخدمين - محسّن لتسجيل كل شيء
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    answer_source TEXT DEFAULT 'database',
                    similarity_score REAL,
                    gemini_response TEXT,
                    user_choice TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                )
            """)

            # جدول إحصائيات الاستخدام
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS usage_statistics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    action TEXT NOT NULL,
                    details TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
                )
            """)

            # إدراج المدير الافتراضي إذا لم يكن موجوداً
            cursor.execute("SELECT COUNT(*) FROM admin_settings WHERE username = ?", ('admin',))
            if cursor.fetchone()[0] == 0:
                admin_password = os.environ.get('ADMIN_PASSWORD', 'admin123')
                if admin_password == 'admin123':
                    logger.warning("⚠️  Using default admin password. Set ADMIN_PASSWORD environment variable for security.")
                password_hash = generate_password_hash(admin_password)
                cursor.execute(
                    "INSERT INTO admin_settings (username, password_hash) VALUES (?, ?)",
                    ('admin', password_hash)
                )
                logger.info("تم إنشاء حساب المدير الافتراضي")
            else:
                logger.info("حساب المدير موجود بالفعل")

            conn.commit()
            logger.info("تم تهيئة قاعدة البيانات بنجاح")

    except sqlite3.Error as e:
        logger.error(f"خطأ في قاعدة البيانات: {e}")
        raise
    except Exception as e:
        logger.error(f"خطأ عام في تهيئة قاعدة البيانات: {e}")
        raise

def migrate_schema():
    """ترحيل مخطط قاعدة البيانات للجداول الموجودة"""
    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            
            # التحقق من وجود الأعمدة المطلوبة وإضافتها إذا لم تكن موجودة
            
            # 1. جدول grades
            cursor.execute("PRAGMA table_info(grades)")
            grades_columns = [row[1] for row in cursor.fetchall()]
            
            if 'display_name' not in grades_columns:
                logger.info("إضافة عمود display_name للجدول grades")
                cursor.execute("ALTER TABLE grades ADD COLUMN display_name TEXT")
                cursor.execute("UPDATE grades SET display_name = name WHERE display_name IS NULL")
            
            if 'description' not in grades_columns:
                logger.info("إضافة عمود description للجدول grades")
                cursor.execute("ALTER TABLE grades ADD COLUMN description TEXT")
            
            # 2. جدول semesters
            cursor.execute("PRAGMA table_info(semesters)")
            semesters_columns = [row[1] for row in cursor.fetchall()]
            
            if 'display_name' not in semesters_columns:
                logger.info("إضافة عمود display_name للجدول semesters")
                cursor.execute("ALTER TABLE semesters ADD COLUMN display_name TEXT")
                cursor.execute("UPDATE semesters SET display_name = name WHERE display_name IS NULL")
            
            if 'description' not in semesters_columns:
                logger.info("إضافة عمود description للجدول semesters")
                cursor.execute("ALTER TABLE semesters ADD COLUMN description TEXT")
            
            # 3. جدول departments - يحتاج grade_id
            cursor.execute("PRAGMA table_info(departments)")
            departments_columns = [row[1] for row in cursor.fetchall()]
            
            if 'display_name' not in departments_columns:
                logger.info("إضافة عمود display_name للجدول departments")
                cursor.execute("ALTER TABLE departments ADD COLUMN display_name TEXT")
                cursor.execute("UPDATE departments SET display_name = name WHERE display_name IS NULL")
            
            if 'description' not in departments_columns:
                logger.info("إضافة عمود description للجدول departments")
                cursor.execute("ALTER TABLE departments ADD COLUMN description TEXT")
                
            if 'grade_id' not in departments_columns:
                logger.info("إضافة عمود grade_id للجدول departments")
                cursor.execute("ALTER TABLE departments ADD COLUMN grade_id INTEGER")
                # تعيين قيمة افتراضية للسجلات الموجودة (يمكن تحديثها لاحقاً)
                cursor.execute("SELECT id FROM grades LIMIT 1")
                first_grade = cursor.fetchone()
                if first_grade:
                    cursor.execute("UPDATE departments SET grade_id = ? WHERE grade_id IS NULL", (first_grade[0],))
            
            # 4. جدول subjects - يحتاج department_id وsemester_id
            cursor.execute("PRAGMA table_info(subjects)")
            subjects_columns = [row[1] for row in cursor.fetchall()]
            
            if 'display_name' not in subjects_columns:
                logger.info("إضافة عمود display_name للجدول subjects")
                cursor.execute("ALTER TABLE subjects ADD COLUMN display_name TEXT")
                cursor.execute("UPDATE subjects SET display_name = name WHERE display_name IS NULL")
            
            if 'description' not in subjects_columns:
                logger.info("إضافة عمود description للجدول subjects")
                cursor.execute("ALTER TABLE subjects ADD COLUMN description TEXT")
            
            # department_id وsemester_id موجودان في المخطط الحالي
            
            conn.commit()
            logger.info("تم ترحيل مخطط قاعدة البيانات بنجاح")
            
    except sqlite3.Error as e:
        logger.error(f"خطأ في ترحيل قاعدة البيانات: {e}")
        raise
    except Exception as e:
        logger.error(f"خطأ عام في ترحيل قاعدة البيانات: {e}")
        raise

# تهيئة قاعدة البيانات عند بداية التطبيق
init_database()
migrate_schema()

def similarity(a, b):
    """حساب درجة التشابه بين نصين"""
    from difflib import SequenceMatcher
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()

def search_in_database(question):
    """البحث في قاعدة البيانات عن إجابة للسؤال"""
    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()

            cursor.execute("""
                SELECT title, content, keywords 
                FROM educational_content 
                WHERE content LIKE ? OR keywords LIKE ? OR title LIKE ?
                ORDER BY created_at DESC
            """, (f'%{question}%', f'%{question}%', f'%{question}%'))

            results = cursor.fetchall()
            best_match = None
            best_score = 0

            for title, content, keywords in results:
                title_score = similarity(question, title)
                content_score = similarity(question, content[:500])

                combined_score = max(title_score, content_score * 0.8)

                if combined_score > best_score and combined_score > 0.3:
                    best_score = combined_score
                    best_match = (title, content, combined_score)

            return best_match

    except Exception as e:
        logger.error(f"خطأ في البحث في قاعدة البيانات: {e}")
        return None

def get_gemini_response(question):
    """الحصول على إجابة من Gemini"""
    if not gemini_model:
        return None, "Gemini غير متاح حالياً"

    try:
        prompt = f"""
        أجب على السؤال التالي باللغة العربية بشكل تعليمي ومفصل:

        السؤال: {question}

        يرجى تقديم إجابة واضحة ومفيدة للطلاب.
        """

        response = gemini_model.generate_content(prompt)
        return response.text, None

    except Exception as e:
        logger.error(f"خطأ في Gemini API: {e}")
        return None, f"خطأ في الاتصال بـ Gemini: {str(e)}"

def compare_responses(db_response, gemini_response, question):
    """مقارنة الإجابات وتحديد ما إذا كانت تخص نفس المنهج"""
    if not db_response or not gemini_response:
        return False, 0

    db_words = set(db_response[1].lower().split())
    gemini_words = set(gemini_response.lower().split())

    common_words = db_words & gemini_words
    similarity_score = len(common_words) / max(len(db_words), len(gemini_words), 1)

    same_curriculum = similarity_score > 0.3

    return same_curriculum, similarity_score

@app.route('/')
def index():
    """الصفحة الرئيسية"""
    try:
        response = app.make_response(render_template('index.html'))
        # إضافة headers لمنع التخزين المؤقت في التطوير
        if os.environ.get('FLASK_ENV') == 'development':
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
        return response
    except Exception as e:
        logger.error(f"خطأ في عرض الصفحة الرئيسية: {e}")
        return f"خطأ في التطبيق: {str(e)}", 500

@app.route('/static/<path:filename>')
def custom_static(filename):
    """ملفات الموارد الثابتة مع منع التخزين المؤقت"""
    response = app.send_static_file(filename)
    if os.environ.get('FLASK_ENV') == 'development':
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response

@app.route('/api/<action>', methods=['GET', 'POST'])
@app.route('/api/', defaults={'action': None}, methods=['GET', 'POST'])
def api_handler(action=None):
    """معالج API موحد لجميع العمليات"""
    try:
        # If action is None, check query parameters or form data
        if action is None:
            if request.method == 'GET':
                action = request.args.get('action')
            else:
                action = request.form.get('action')
        
        # Map JavaScript action names to backend function names
        action_mapping = {
            'get_grades': 'grades',
            'get_semesters': 'semesters', 
            'get_departments': 'departments',
            'get_subjects': 'subjects',
            'get_users': 'users',
            'get_conversations': 'conversations',
            'validate_admin_session': 'check_admin_session',
            'get_dashboard_stats': 'dashboard_stats',
            'admin_login': 'login',
            'admin_logout': 'logout',
            'ask_question': 'chat'
        }
        
        # Map action if needed
        if action in action_mapping:
            action = action_mapping[action]

        if request.method == 'GET':
            if action == 'grades':
                return get_grades()
            elif action == 'semesters':
                return get_semesters()
            elif action == 'departments':
                return get_departments()
            elif action == 'subjects':
                return get_subjects()
            elif action == 'users':
                return get_users()
            elif action == 'conversations':
                return get_conversations()
            elif action == 'check_admin_session':
                return check_admin_session()
            elif action == 'dashboard_stats':
                return get_dashboard_stats()
            else:
                return jsonify({
                    'success': False,
                    'error': 'عملية غير مدعومة',
                    'available_actions': ['get_grades', 'get_semesters', 'get_departments', 'get_subjects', 'get_users', 'get_conversations', 'validate_admin_session', 'get_dashboard_stats']
                }), 400

        elif request.method == 'POST':
            if action == 'chat':
                return handle_chat()
            elif action == 'login':
                return admin_login()
            elif action == 'logout':
                return admin_logout()
            elif action == 'add_grade':
                return add_grade()
            elif action == 'add_semester':
                return add_semester()
            elif action == 'add_department':
                return add_department()
            elif action == 'add_subject':
                return add_subject()
            elif action == 'delete_grade':
                return delete_grade()
            elif action == 'delete_department':
                return delete_department()
            elif action == 'delete_subject':
                return delete_subject()
            elif action == 'register_user':
                return register_user()
            else:
                return jsonify({
                    'success': False,
                    'error': 'عملية غير مدعومة'
                }), 400

    except Exception as e:
        logger.error(f"خطأ في معالج API: {e}")
        return jsonify({
            'success': False,
            'error': 'حدث خطأ في الخادم، يرجى المحاولة مرة أخرى'
        }), 500

# وظائف الحصول على البيانات
def get_grades():
    """الحصول على قائمة الفرق"""
    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, COALESCE(display_name, name) AS display_name, COALESCE(description, '') AS description FROM grades ORDER BY name")
            grades = [
                {
                    'id': row[0],
                    'name': row[1],
                    'display_name': row[2],
                    'description': row[3]
                }
                for row in cursor.fetchall()
            ]
            return jsonify({'success': True, 'data': grades})
    except Exception as e:
        logger.error(f"خطأ في الحصول على الفرق: {e}")
        return jsonify({'success': False, 'error': 'خطأ في قاعدة البيانات'}), 500

def get_semesters():
    """الحصول على قائمة الفصول"""
    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, COALESCE(display_name, name) AS display_name, COALESCE(description, '') AS description FROM semesters ORDER BY name")
            semesters = [
                {
                    'id': row[0],
                    'name': row[1],
                    'display_name': row[2],
                    'description': row[3]
                }
                for row in cursor.fetchall()
            ]
            return jsonify({'success': True, 'data': semesters})
    except Exception as e:
        logger.error(f"خطأ في الحصول على الفصول: {e}")
        return jsonify({'success': False, 'error': 'خطأ في قاعدة البيانات'}), 500

def get_departments():
    """الحصول على قائمة الأقسام"""
    try:
        grade_id = request.args.get('grade_id')
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()

            if grade_id:
                cursor.execute("""
                    SELECT d.id, d.name, COALESCE(d.display_name, d.name) AS display_name, COALESCE(d.description, '') AS description, COALESCE(g.display_name, g.name) AS grade_name
                    FROM departments d
                    JOIN grades g ON d.grade_id = g.id
                    WHERE d.grade_id = ?
                    ORDER BY d.name
                """, (grade_id,))
            else:
                cursor.execute("""
                    SELECT d.id, d.name, COALESCE(d.display_name, d.name) AS display_name, COALESCE(d.description, '') AS description, COALESCE(g.display_name, g.name) AS grade_name
                    FROM departments d
                    JOIN grades g ON d.grade_id = g.id
                    ORDER BY g.name, d.name
                """)

            departments = [
                {
                    'id': row[0],
                    'name': row[1],
                    'display_name': row[2],
                    'description': row[3],
                    'grade_name': row[4]
                }
                for row in cursor.fetchall()
            ]
            return jsonify({'success': True, 'data': departments})
    except Exception as e:
        logger.error(f"خطأ في الحصول على الأقسام: {e}")
        return jsonify({'success': False, 'error': 'خطأ في قاعدة البيانات'}), 500

def get_subjects():
    """الحصول على قائمة المواد"""
    try:
        department_id = request.args.get('department_id')
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()

            if department_id:
                cursor.execute("""
                    SELECT s.id, s.name, COALESCE(s.display_name, s.name) AS display_name, COALESCE(s.description, '') AS description, COALESCE(d.display_name, d.name) AS department_name, COALESCE(sem.display_name, sem.name) AS semester_name
                    FROM subjects s
                    JOIN departments d ON s.department_id = d.id
                    LEFT JOIN semesters sem ON s.semester_id = sem.id
                    WHERE s.department_id = ?
                    ORDER BY s.name
                """, (department_id,))
            else:
                cursor.execute("""
                    SELECT s.id, s.name, COALESCE(s.display_name, s.name) AS display_name, COALESCE(s.description, '') AS description, COALESCE(d.display_name, d.name) AS department_name, COALESCE(sem.display_name, sem.name) AS semester_name
                    FROM subjects s
                    JOIN departments d ON s.department_id = d.id
                    LEFT JOIN semesters sem ON s.semester_id = sem.id
                    ORDER BY d.name, s.name
                """)

            subjects = [
                {
                    'id': row[0],
                    'name': row[1],
                    'display_name': row[2],
                    'description': row[3],
                    'department_name': row[4],
                    'semester_name': row[5]
                }
                for row in cursor.fetchall()
            ]
            return jsonify({'success': True, 'data': subjects})
    except Exception as e:
        logger.error(f"خطأ في الحصول على المواد: {e}")
        return jsonify({'success': False, 'error': 'خطأ في قاعدة البيانات'}), 500

def get_users():
    """الحصول على قائمة المستخدمين"""
    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, username, display_name, created_at, last_active
                FROM users 
                ORDER BY last_active DESC
            """)
            users = [
                {
                    'id': row[0],
                    'username': row[1],
                    'display_name': row[2],
                    'created_at': row[3],
                    'last_active': row[4]
                }
                for row in cursor.fetchall()
            ]
            return jsonify({'success': True, 'data': users})
    except Exception as e:
        logger.error(f"خطأ في الحصول على المستخدمين: {e}")
        return jsonify({'success': False, 'error': 'خطأ في قاعدة البيانات'}), 500

def get_conversations():
    """الحصول على محادثات المستخدمين للمطور"""
    try:
        user_id = request.args.get('user_id')
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()

            if user_id:
                cursor.execute("""
                    SELECT c.id, u.display_name, c.question, c.answer, c.answer_source, 
                           c.similarity_score, c.created_at
                    FROM user_conversations c
                    JOIN users u ON c.user_id = u.id
                    WHERE c.user_id = ?
                    ORDER BY c.created_at DESC
                """, (user_id,))
            else:
                cursor.execute("""
                    SELECT c.id, u.display_name, c.question, c.answer, c.answer_source, 
                           c.similarity_score, c.created_at
                    FROM user_conversations c
                    JOIN users u ON c.user_id = u.id
                    ORDER BY c.created_at DESC
                    LIMIT 100
                """)

            conversations = [
                {
                    'id': row[0],
                    'user_name': row[1],
                    'question': row[2],
                    'answer': row[3],
                    'answer_source': row[4],
                    'similarity_score': row[5],
                    'created_at': row[6]
                }
                for row in cursor.fetchall()
            ]
            return jsonify({'success': True, 'data': conversations})
    except Exception as e:
        logger.error(f"خطأ في الحصول على المحادثات: {e}")
        return jsonify({'success': False, 'error': 'خطأ في قاعدة البيانات'}), 500

# باقي الوظائف... سأكتبها في خلية منفصلة لتجنب التعقيد

def register_user():
    """تسجيل مستخدم جديد أو تحديث النشاط"""
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        display_name = data.get('display_name', username).strip()

        if not username:
            return jsonify({'success': False, 'error': 'اسم المستخدم مطلوب'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()

            # التحقق من وجود المستخدم
            cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
            user = cursor.fetchone()

            if user:
                # تحديث آخر نشاط
                cursor.execute(
                    "UPDATE users SET last_active = CURRENT_TIMESTAMP WHERE id = ?",
                    (user[0],)
                )
                user_id = user[0]
            else:
                # إنشاء مستخدم جديد
                cursor.execute(
                    "INSERT INTO users (username, display_name) VALUES (?, ?)",
                    (username, display_name)
                )
                user_id = cursor.lastrowid

            conn.commit()

            # حفظ معلومات المستخدم في الجلسة
            session['user_id'] = user_id
            session['username'] = username
            session['display_name'] = display_name

            return jsonify({
                'success': True, 
                'message': 'تم تسجيل الدخول بنجاح',
                'user_id': user_id
            })

    except Exception as e:
        logger.error(f"خطأ في تسجيل المستخدم: {e}")
        return jsonify({'success': False, 'error': 'خطأ في تسجيل المستخدم'}), 500

def handle_chat():
    """معالجة رسائل المحادثة مع النظام المحسّن"""
    try:
        data = request.get_json()
        question = data.get('message', '').strip()
        user_choice = data.get('choice', '').strip()

        # التحقق من وجود المستخدم في الجلسة
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({
                'success': False,
                'error': 'يرجى تسجيل اسمك أولاً'
            }), 401

        if not question and not user_choice:
            return jsonify({'success': False, 'error': 'الرسالة فارغة'}), 400

        # إذا كان المستخدم يجيب على سؤال عرض الإجابة
        if user_choice in ['نعم', 'لا', 'yes', 'no']:
            gemini_response = session.get('pending_gemini_response')
            if gemini_response and user_choice in ['نعم', 'yes']:
                response_text = f"إجابة مولّدة (ليست من المنهج المقرر):\n\n{gemini_response}"

                # حفظ في قاعدة البيانات
                with sqlite3.connect(DATABASE_PATH) as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO user_conversations 
                        (user_id, question, answer, answer_source, gemini_response, user_choice)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (user_id, session.get('last_question', ''), response_text, 'gemini_approved', gemini_response, 'نعم'))
                    conn.commit()

                # تنظيف الجلسة
                session.pop('pending_gemini_response', None)
                session.pop('last_question', None)

                return jsonify({
                    'success': True,
                    'message': response_text,
                    'source': 'gemini_approved'
                })
            else:
                # المستخدم رفض عرض الإجابة
                session.pop('pending_gemini_response', None)
                session.pop('last_question', None)
                return jsonify({
                    'success': True,
                    'message': 'تم. يمكنك طرح سؤال آخر.',
                    'source': 'system'
                })

        # البحث في قاعدة البيانات أولاً
        db_result = search_in_database(question)

        if db_result and db_result[2] > 0.5:
            # إجابة من قاعدة البيانات
            response_text = f"**{db_result[0]}**\n\n{db_result[1]}"

            # حفظ المحادثة
            with sqlite3.connect(DATABASE_PATH) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO user_conversations 
                    (user_id, question, answer, answer_source, similarity_score)
                    VALUES (?, ?, ?, ?, ?)
                """, (user_id, question, response_text, 'database', db_result[2]))
                conn.commit()

            return jsonify({
                'success': True,
                'message': response_text,
                'source': 'database',
                'similarity': db_result[2]
            })

        # إذا لم توجد إجابة جيدة في قاعدة البيانات، استخدم Gemini
        gemini_response, gemini_error = get_gemini_response(question)

        if gemini_error:
            return jsonify({
                'success': False,
                'error': f'لم أجد إجابة مناسبة في المناهج المقررة، كما أن الخدمة الذكية غير متاحة حالياً. {gemini_error}'
            }), 500

        if not gemini_response:
            return jsonify({
                'success': False,
                'error': 'لم أجد إجابة مناسبة لسؤالك في المناهج المقررة.'
            }), 404

        # مقارنة الإجابات إذا وُجدت إجابة في قاعدة البيانات
        if db_result:
            same_curriculum, similarity_score = compare_responses(db_result, gemini_response, question)

            if same_curriculum:
                # نفس المنهج - عرض إجابة قاعدة البيانات
                response_text = f"**{db_result[0]}**\n\n{db_result[1]}"

                # حفظ المحادثة
                with sqlite3.connect(DATABASE_PATH) as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO user_conversations 
                        (user_id, question, answer, answer_source, similarity_score, gemini_response)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (user_id, question, response_text, 'database_verified', similarity_score, gemini_response))
                    conn.commit()

                return jsonify({
                    'success': True,
                    'message': response_text,
                    'source': 'database_verified',
                    'similarity': similarity_score
                })
            else:
                # ليس نفس المنهج - اسأل المستخدم
                session['pending_gemini_response'] = gemini_response
                session['last_question'] = question

                return jsonify({
                    'success': True,
                    'message': 'هذا السؤال غير مقرر في المناهج الدراسية. هل تريد عرض الإجابة المولّدة؟\n\nأجب بـ "نعم" أو "لا"',
                    'source': 'confirmation_needed',
                    'awaiting_choice': True
                })
        else:
            # لا توجد إجابة في قاعدة البيانات - اسأل المستخدم مباشرة
            session['pending_gemini_response'] = gemini_response
            session['last_question'] = question

            return jsonify({
                'success': True,
                'message': 'هذا السؤال غير مقرر في المناهج الدراسية. هل تريد عرض الإجابة المولّدة؟\n\nأجب بـ "نعم" أو "لا"',
                'source': 'confirmation_needed',
                'awaiting_choice': True
            })

    except Exception as e:
        logger.error(f"خطأ في معالجة المحادثة: {e}")
        return jsonify({
            'success': False,
            'error': 'حدث خطأ في معالجة سؤالك، يرجى المحاولة مرة أخرى'
        }), 500

# وظائف إدارة الفرق والأقسام
def get_dashboard_stats():
    """الحصول على إحصائيات لوحة التحكم"""
    try:
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            
            # عدد الفرق
            cursor.execute("SELECT COUNT(*) FROM grades")
            grades_count = cursor.fetchone()[0]
            
            # عدد الأقسام  
            cursor.execute("SELECT COUNT(*) FROM departments")
            departments_count = cursor.fetchone()[0]
            
            # عدد المواد
            cursor.execute("SELECT COUNT(*) FROM subjects")
            subjects_count = cursor.fetchone()[0]
            
            # عدد المحادثات
            cursor.execute("SELECT COUNT(*) FROM user_conversations")
            conversations_count = cursor.fetchone()[0]
            
            # عدد المستخدمين
            cursor.execute("SELECT COUNT(*) FROM users")
            users_count = cursor.fetchone()[0]

            stats = {
                'grades': grades_count,
                'departments': departments_count,
                'subjects': subjects_count,
                'conversations': conversations_count,
                'users': users_count
            }
            
            return jsonify({'success': True, 'data': stats})
    except Exception as e:
        logger.error(f"خطأ في الحصول على الإحصائيات: {e}")
        return jsonify({'success': False, 'error': 'خطأ في قاعدة البيانات'}), 500

def add_semester():
    """إضافة فصل دراسي جديد"""
    try:
        data = request.get_json() or {}
        if not data:
            # Try form data if no JSON
            data = {
                'name': request.form.get('name', '').strip(),
                'display_name': request.form.get('display_name', '').strip(), 
                'description': request.form.get('description', '').strip()
            }
            
        name = data.get('name', '').strip()
        display_name = data.get('display_name', '').strip()
        description = data.get('description', '').strip()

        if not name or not display_name:
            return jsonify({'success': False, 'error': 'الاسم والاسم المعروض مطلوبان'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO semesters (name, display_name, description) VALUES (?, ?, ?)",
                (name, display_name, description)
            )
            conn.commit()
            
            return jsonify({
                'success': True, 
                'message': 'تم إضافة الفصل الدراسي بنجاح',
                'data': {
                    'id': cursor.lastrowid,
                    'name': name,
                    'display_name': display_name,
                    'description': description
                }
            })

    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'هذا الفصل الدراسي موجود بالفعل'}), 400
    except Exception as e:
        logger.error(f"خطأ في إضافة الفصل الدراسي: {e}")
        return jsonify({'success': False, 'error': 'خطأ في قاعدة البيانات'}), 500

def add_grade():
    """إضافة فرقة جديدة"""
    try:
        data = request.get_json() or {}
        if not data:
            # Try form data if no JSON
            data = {
                'name': request.form.get('name', '').strip(),
                'display_name': request.form.get('display_name', '').strip(),
                'description': request.form.get('description', '').strip()
            }
            
        name = data.get('name', '').strip()
        display_name = data.get('display_name', '').strip()
        description = data.get('description', '').strip()

        if not name or not display_name:
            return jsonify({'success': False, 'error': 'الاسم والاسم المعروض مطلوبان'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO grades (name, display_name, description) VALUES (?, ?, ?)",
                (name, display_name, description)
            )
            conn.commit()

        return jsonify({'success': True, 'message': 'تم إضافة الفرقة بنجاح'})

    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'اسم الفرقة موجود مسبقاً'}), 400
    except Exception as e:
        logger.error(f"خطأ في إضافة الفرقة: {e}")
        return jsonify({'success': False, 'error': 'خطأ في إضافة الفرقة'}), 500

def add_department():
    """إضافة قسم جديد"""
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        display_name = data.get('display_name', '').strip()
        grade_id = data.get('grade_id')
        description = data.get('description', '').strip()

        if not name or not display_name or not grade_id:
            return jsonify({'success': False, 'error': 'جميع البيانات الأساسية مطلوبة'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO departments (name, display_name, grade_id, description) VALUES (?, ?, ?, ?)",
                (name, display_name, grade_id, description)
            )
            conn.commit()

        return jsonify({'success': True, 'message': 'تم إضافة القسم بنجاح'})

    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'اسم القسم موجود مسبقاً في هذه الفرقة'}), 400
    except Exception as e:
        logger.error(f"خطأ في إضافة القسم: {e}")
        return jsonify({'success': False, 'error': 'خطأ في إضافة القسم'}), 500

def add_subject():
    """إضافة مادة جديدة"""
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        display_name = data.get('display_name', '').strip()
        department_id = data.get('department_id')
        semester_id = data.get('semester_id')
        description = data.get('description', '').strip()

        if not name or not display_name or not department_id:
            return jsonify({'success': False, 'error': 'جميع البيانات الأساسية مطلوبة'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO subjects (name, display_name, department_id, semester_id, description) VALUES (?, ?, ?, ?, ?)",
                (name, display_name, department_id, semester_id, description)
            )
            conn.commit()

        return jsonify({'success': True, 'message': 'تم إضافة المادة بنجاح'})

    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'اسم المادة موجود مسبقاً في هذا القسم والفصل'}), 400
    except Exception as e:
        logger.error(f"خطأ في إضافة المادة: {e}")
        return jsonify({'success': False, 'error': 'خطأ في إضافة المادة'}), 500

def delete_grade():
    """حذف فرقة"""
    try:
        data = request.get_json()
        grade_id = data.get('grade_id')

        if not grade_id:
            return jsonify({'success': False, 'error': 'معرف الفرقة مطلوب'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM grades WHERE id = ?", (grade_id,))

            if cursor.rowcount == 0:
                return jsonify({'success': False, 'error': 'الفرقة غير موجودة'}), 404

            conn.commit()

        return jsonify({'success': True, 'message': 'تم حذف الفرقة بنجاح'})

    except Exception as e:
        logger.error(f"خطأ في حذف الفرقة: {e}")
        return jsonify({'success': False, 'error': 'خطأ في حذف الفرقة'}), 500

def delete_department():
    """حذف قسم"""
    try:
        data = request.get_json()
        department_id = data.get('department_id')

        if not department_id:
            return jsonify({'success': False, 'error': 'معرف القسم مطلوب'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM departments WHERE id = ?", (department_id,))

            if cursor.rowcount == 0:
                return jsonify({'success': False, 'error': 'القسم غير موجود'}), 404

            conn.commit()

        return jsonify({'success': True, 'message': 'تم حذف القسم بنجاح'})

    except Exception as e:
        logger.error(f"خطأ في حذف القسم: {e}")
        return jsonify({'success': False, 'error': 'خطأ في حذف القسم'}), 500

def delete_subject():
    """حذف مادة"""
    try:
        data = request.get_json()
        subject_id = data.get('subject_id')

        if not subject_id:
            return jsonify({'success': False, 'error': 'معرف المادة مطلوب'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))

            if cursor.rowcount == 0:
                return jsonify({'success': False, 'error': 'المادة غير موجودة'}), 404

            conn.commit()

        return jsonify({'success': True, 'message': 'تم حذف المادة بنجاح'})

    except Exception as e:
        logger.error(f"خطأ في حذف المادة: {e}")
        return jsonify({'success': False, 'error': 'خطأ في حذف المادة'}), 500

def admin_login():
    """تسجيل دخول المدير"""
    try:
        data = request.get_json()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()

        if not username or not password:
            return jsonify({'success': False, 'error': 'اسم المستخدم وكلمة المرور مطلوبان'}), 400

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, password_hash FROM admin_settings WHERE username = ?",
                (username,)
            )
            admin = cursor.fetchone()

            if not admin or not check_password_hash(admin[1], password):
                return jsonify({'success': False, 'error': 'اسم المستخدم أو كلمة المرور غير صحيحة'}), 401

            # تحديث آخر دخول
            cursor.execute(
                "UPDATE admin_settings SET last_login = CURRENT_TIMESTAMP WHERE id = ?",
                (admin[0],)
            )
            conn.commit()

            # حفظ في الجلسة
            session['admin_id'] = admin[0]
            session['admin_logged_in'] = True

            return jsonify({'success': True, 'message': 'تم تسجيل الدخول بنجاح'})

    except Exception as e:
        logger.error(f"خطأ في تسجيل دخول المدير: {e}")
        return jsonify({'success': False, 'error': 'خطأ في تسجيل الدخول'}), 500

def admin_logout():
    """تسجيل خروج المدير"""
    session.pop('admin_id', None)
    session.pop('admin_logged_in', None)
    return jsonify({'success': True, 'message': 'تم تسجيل الخروج بنجاح'})

@app.route('/admin/check')
def check_admin_session():
    """التحقق من جلسة المدير"""
    return jsonify({
        'logged_in': session.get('admin_logged_in', False)
    })

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """عرض الملفات المرفوعة"""
    try:
        return send_from_directory(UPLOAD_FOLDER, filename)
    except FileNotFoundError:
        return jsonify({'error': 'الملف غير موجود'}), 404
    except Exception as e:
        logger.error(f"خطأ في عرض الملف: {e}")
        return jsonify({'error': 'خطأ في عرض الملف'}), 500

@app.route('/upload', methods=['POST'])
def upload_file():
    """رفع الملفات التعليمية"""
    try:
        # التحقق من صلاحية المدير
        if not session.get('admin_logged_in'):
            return jsonify({'success': False, 'error': 'يجب تسجيل الدخول كمدير'}), 401

        if 'file' not in request.files:
            return jsonify({'success': False, 'error': 'لم يتم اختيار ملف'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'لم يتم اختيار ملف'}), 400

        if not allowed_file(file.filename):
            return jsonify({'success': False, 'error': 'نوع الملف غير مدعوم'}), 400

        # إنشاء مجلد التحميل إذا لم يكن موجوداً
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)

        # حفظ الملف
        filename = secure_filename(file.filename)
        timestamp = str(int(time.time()))
        filename = f"{timestamp}_{filename}"
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        file.save(file_path)

        # استخراج النص من الملف (مبسط)
        content = ""
        try:
            if filename.endswith('.txt'):
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
        except Exception as e:
            logger.warning(f"فشل في قراءة محتوى الملف: {e}")

        # حفظ في قاعدة البيانات
        title = request.form.get('title', filename)
        subject_id = request.form.get('subject_id') or None
        keywords = request.form.get('keywords', '')

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO educational_content 
                (title, content, subject_id, file_path, content_type, keywords)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (title, content, subject_id, filename, 'file', keywords))
            conn.commit()

        return jsonify({'success': True, 'message': 'تم رفع الملف بنجاح', 'filename': filename})

    except Exception as e:
        logger.error(f"خطأ في رفع الملف: {e}")
        return jsonify({'success': False, 'error': 'خطأ في رفع الملف'}), 500

# معالج الأخطاء المخصص
@app.errorhandler(404)
def not_found_error(error):
    return jsonify({'error': 'الصفحة غير موجودة'}), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"خطأ داخلي في الخادم: {error}")
    return jsonify({'error': 'حدث خطأ داخلي في الخادم'}), 500

@app.errorhandler(Exception)
def handle_exception(e):
    logger.error(f"خطأ غير متوقع: {e}")
    return jsonify({'error': 'حدث خطأ غير متوقع، يرجى المحاولة مرة أخرى'}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') != 'production'

    logger.info(f"بدء تشغيل التطبيق على البورت {port}")
    app.run(host='0.0.0.0', port=port, debug=debug)
