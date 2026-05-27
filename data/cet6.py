import docx
import pandas as pd
import sqlite3
import os
import re

# 获取脚本所在目录 (data/)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DOCX_PATH = os.path.join(BASE_DIR, "cet6.docx")
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "app.db")

def read_docx_table(file_path=DEFAULT_DOCX_PATH):
    """读取docx中的表格数据，转为DataFrame"""
    try:
        doc = docx.Document(file_path)
        print(f"成功打开docx文件：{file_path}")
    except Exception as e:
        print(f"打开docx文件失败：{e}")
        raise

    # 提取所有表格数据
    all_data = []
    for table in doc.tables:
        headers = [cell.text.strip() for cell in table.rows[0].cells]
        for row in table.rows[1:]:
            row_data = [cell.text.strip() for cell in row.cells]
            if any(row_data):
                all_data.append(dict(zip(headers, row_data)))

    if not all_data:
        raise ValueError("docx文件中未找到有效表格数据")

    df = pd.DataFrame(all_data)
    print(f"成功读取表格数据，共{len(df)}行")
    return df


def clean_vocab_data(file_path=DEFAULT_DOCX_PATH):
    """清理词汇数据：仅处理释义列（分号→逗号精简 + 特殊字符清洗），单词/音标保留原样"""
    df = read_docx_table(file_path)

    # 列名校验
    required_columns = ["单词", "音标", "释义"]
    df.columns = [col.strip() for col in df.columns]
    if not all(col in df.columns for col in required_columns):
        print(f"文件中的列名：{df.columns.tolist()}")
        raise ValueError(f"文件缺少必要列，需要包含：{required_columns}")

    df_clean = df[required_columns].copy()

    # 核心1：释义的分号→逗号精简 + 特殊字符清洗（仅作用于释义）
    def clean_definition(def_str):
        if not def_str or pd.isna(def_str):
            return ""

        def_str = str(def_str).strip()

        # 第一步：处理分号（中英文）
        semicolon_index_cn = def_str.find("；")
        semicolon_index_en = def_str.find(";")
        semicolon_index = semicolon_index_cn if semicolon_index_cn != -1 else semicolon_index_en
        if semicolon_index != -1:
            def_str = def_str[:semicolon_index].strip()

        # 第二步：处理逗号（中英文）
        comma_index_cn = def_str.find("，")
        comma_index_en = def_str.find(",")
        comma_index = comma_index_cn if comma_index_cn != -1 else comma_index_en
        if comma_index != -1:
            def_str = def_str[:comma_index].strip()

        # 第三步：仅对释义清洗SQL敏感特殊字符（解决#导致的报错）
        def_str = re.sub(r'[#`\\\'\"~^&*()]', '', def_str)  # 移除SQL敏感字符
        def_str = re.sub(r'\s+', ' ', def_str)  # 规整空格
        return def_str.strip()

    # 仅对释义列应用清理逻辑，单词/音标保留原始内容
    df_clean["释义"] = df_clean["释义"].apply(clean_definition)

    # 仅过滤空单词行（不修改单词/音标内容）
    df_clean = df_clean[df_clean["单词"].notna() & (df_clean["单词"] != "")].reset_index(drop=True)

    # 打印示例
    if len(df_clean) > 0:
        print("\n释义清理效果示例：")
        sample = df_clean.head(3)
        for idx, row in sample.iterrows():
            print(f"单词：{row['单词']} → 音标：{row['音标']} → 清理后释义：{row['释义']}")

    print(f"数据清理完成，有效数据{len(df_clean)}行")
    return df_clean


def create_db_and_table(db_name=DEFAULT_DB_PATH):
    """创建数据库和词汇表"""
    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()
    create_table_sql = """
                       CREATE TABLE IF NOT EXISTS vocabulary \
                       ( \
                           id         INTEGER PRIMARY KEY AUTOINCREMENT, \
                           word       TEXT NOT NULL, \
                           phonetic   TEXT, \
                           definition TEXT, \
                           UNIQUE (word)
                       ) \
                       """
    cursor.execute(create_table_sql)
    conn.commit()
    print(f"\n数据库{db_name}和表vocabulary创建成功")
    return conn


def import_data_to_db(conn, df):
    """批量导入数据（分批插入+错误定位）"""
    cursor = conn.cursor()
    insert_sql = """
                 INSERT OR IGNORE INTO vocabulary (word, phonetic, definition)
                 VALUES (?, ?, ?) \
                 """

    # 分批插入，便于定位错误行
    batch_size = 100
    total_inserted = 0

    for i in range(0, len(df), batch_size):
        batch_df = df.iloc[i:i + batch_size]
        data_list = []

        for idx, row in batch_df.iterrows():
            # 直接取原始值，不做额外清洗
            word = row["单词"].strip() if pd.notna(row["单词"]) else ""
            phonetic = row["音标"] if pd.notna(row["音标"]) else ""
            definition = row["释义"] if pd.notna(row["释义"]) else ""
            data_list.append((word, phonetic, definition))

        try:
            cursor.executemany(insert_sql, data_list)
            conn.commit()
            batch_inserted = cursor.rowcount
            total_inserted += batch_inserted
            print(f"已导入第{i // batch_size + 1}批，本批新增{batch_inserted}条")
        except Exception as e:
            print(f"\n插入第{i // batch_size + 1}批数据时出错：{e}")
            print(f"出错批次的部分数据示例：{data_list[:3]}")
            conn.rollback()
            raise  # 终止执行，避免继续出错

    # 验证总数
    cursor.execute("SELECT COUNT(*) FROM vocabulary")
    total_count = cursor.fetchone()[0]
    print(f"\n累计成功导入{total_inserted}条词汇数据")
    print(f"数据库中现有词汇总数：{total_count}")
    return total_inserted


def main():
    """主函数"""
    file_name = DEFAULT_DOCX_PATH
    if not os.path.exists(file_name):
        print(f"错误：文件{file_name}不存在，请确保文件在当前目录")
        return

    # 依赖提示
    print("=" * 50)
    print("若未安装依赖，请先执行：")
    print("pip install pandas python-docx sqlite3")
    print("=" * 50 + "\n")

    # 核心流程
    conn = None
    try:
        # 1. 数据清理（仅处理释义）
        df_clean = clean_vocab_data(file_name)

        # 2. 创建数据库
        conn = create_db_and_table(DEFAULT_DB_PATH)

        # 3. 导入数据
        import_data_to_db(conn, df_clean)

        # 仅成功时打印完成
        print("\n✅ 词汇表导入完成！")

    except Exception as e:
        print(f"\n❌ 执行失败：{e}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            conn.close()
            print("数据库连接已关闭")


if __name__ == "__main__":
    main()