import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
import logging
from app import create_app
from app.extensions import db
from app.models import Idiom
from tqdm import tqdm

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def import_idioms(csv_path):
    app = create_app()
    with app.app_context():
        if not os.path.exists(csv_path):
            logger.error(f"找不到文件: {csv_path}")
            return

        logger.info(f"正在读取 CSV 文件: {csv_path}...")
        # 读取数据
        df = pd.read_csv(csv_path)
        
        # 清理空值（如果有的话）
        df = df.where(pd.notnull(df), None)

        logger.info(f"准备入库 {len(df)} 条成语数据...")

        # 在导入前清空旧成语数据，可以取消下面这两行的注释：
        # Idiom.query.delete()
        # db.session.commit()

        idiom_objs = []
        batch_size = 1000  # 成语数据通常较多，分批处理
        
        for index, row in tqdm(df.iterrows(), total=len(df), desc="转换数据"):
            idiom = Idiom(
                derivation=row.get('derivation'),
                example=row.get('example'),
                explanation=row.get('explanation'),
                pinyin=row.get('pinyin'),
                word=row.get('word'),
                abbreviation=row.get('abbreviation'),
                pinyin_r=row.get('pinyin_r'),
                first=row.get('first'),
                last=row.get('last')
            )
            idiom_objs.append(idiom)

            # 分批提交到数据库
            if len(idiom_objs) >= batch_size:
                db.session.bulk_save_objects(idiom_objs)
                db.session.commit()
                idiom_objs = []

        # 提交剩余数据
        if idiom_objs:
            db.session.bulk_save_objects(idiom_objs)
            db.session.commit()

        logger.info(f"🎉 成功！成语表数据导入完成。")

if __name__ == "__main__":
    CSV_FILE = os.path.join("data", "idiom.csv")
    import_idioms(CSV_FILE)
