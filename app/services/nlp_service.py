#app/services/nlp_service.py
import jieba
import os
import json
import torch
import logging
import re
import math
import numpy as np
import threading
from sentence_transformers import SentenceTransformer, util

class NLPService:
    _instance = None
    model = None
    device = None
    is_ready = False
    _init_lock = None
    # 停用词集合
    stopwords = set()
    # --- ML 数据结构 ---
    # corpus_tensor: 存放所有题目的向量矩阵 (N, 1024)，驻留在 GPU
    _corpus_tensor = None
    # corpus_data: 存放题目元数据 (ID, 答案等)，驻留在内存
    _corpus_data = []
    # --- BM25+ 数据结构 ---
    _BM25_K1 = 1.5
    _BM25_B = 0.75
    _BM25_DELTA = 1.0
    _bm25_idf = {}         # key: word, value: idf_score
    _bm25_inverted = {}    # key: word, value: {doc_idx: freq}
    _bm25_doc_lens = []    # 文档长度列表，索引对齐 _corpus_data
    _bm25_avgdl = 0.0      # 平均文档长度
    _std_q_map = {}         # std_q -> corpus_data 索引，O(1) 精确匹配
    # --- 公式矩阵扩展 ---
    _formula_tensor = None
    _formula_data = []
    _RRF_K = 10            # RRF 融合参数，小语料用小值拉开排名差距
    _RECALL_TOP_K = 5      # 每路召回数量
    MODEL_PATH = os.path.join(os.getcwd(), 'model_cache_qwen')
    MODEL_NAME = 'Qwen/Qwen3-Embedding-0.6B'
    # 定义停用词路径
    STOPWORDS_PATH = os.path.join(os.getcwd(), 'stopwords.txt')
    # 定义类级别的分类配置
    CATEGORY_CONFIG = {
        "subject": {
            "name": "学科限定",
            "words": {'英文', '英语', '语文', '数学', '物理', '化学', '生物', '地理', '历史', '计算机', '政治'},
            "missing_penalty": 0.25,
            "redundant_penalty": 0.02
        },
        "logic": {
            "name": "逻辑反转",
            "words": {
                '不', '非', '除了', '错误', '不属于', '不存在', '不包含', '没有', '不是', 
                '不符合', '否定', '无关', '不得', '不可', '不能', '未必',
                '大于', '小于', '等于', '不等于', '至少', '至多'
            },
            "antonyms": [
                ('大', '小'), ('长', '短'), ('快', '慢'), ('高', '矮'), ('胖', '瘦'), ('美', '丑'), ('新', '旧'), ('冷', '热'), ('硬', '软'), ('轻', '重'), ('强', '弱'), ('富', '穷'), ('聪明', '愚蠢'), ('勇敢', '胆怯'), ('干净', '肮脏'), ('安静', '喧闹'),
                ('增加', '减少'), ('上升', '下降'), ('加速', '减速'), ('正数', '负数'),('来', '去'), ('进', '出'), ('开', '关'), ('推', '拉'), ('买', '卖'), ('借', '还'), ('开始', '结束'), ('出现', '消失'), ('前进', '后退'), ('向左', '向右'), ('输入', '输出'),
                ('正相关', '负相关'), ('正电荷', '负电荷'), ('内部', '外部'), ('主动', '被动'),('前', '后'), ('左', '右'), ('上', '下'), ('里', '外') ,('过去', '未来'), ('白天', '黑夜'), ('起点', '终点'), ('原因', '结果'), ('整体', '部分'), ('一般', '特殊'), 
                ('绝对', '相对'), ('抽象', '具体'),('正', '负'), ('吸引', '排斥'), ('引力', '斥力'), ('正极', '负极'),('阳极', '阴极'), ('正反馈', '负反馈'), ('高温', '低温'), ('干燥', '潮湿'),('优点', '缺点'), ('成功', '失败'), ('安全', '危险'), ('主观', '客观'),
                ('褒义', '贬义'), ('同义', '反义'), ('肯定', '疑问'), ('反问', '陈述'),('正反应', '逆反应'), ('主语', '宾语'), ('唯物主义', '唯心主义'), ('酸性', '碱性'), ('溶解', '沉淀'), ('吸热', '放热'),
                ('分子', '分母'), ('奇数', '偶数'), ('充分', '必要'), ('最大值', '最小值'),('递增', '递减'), ('开区间', '闭区间'), ('有理数', '无理数'), ('资本主义', '社会主义'), ('理论', '实践'), ('宏观', '微观'),('动态', '静态'), ('必然', '偶然'),
                ('实像', '虚像'), ('串联', '并联'), ('超重', '失重'), ('波峰', '波谷'),('入射', '反射'), ('动力', '阻力'), ('氧化', '还原'), ('有机物', '无机物'),
                ('电解质', '非电解质'), ('取代', '加成'), ('饱和', '不饱和'), ('离子键', '共价键'),('显性', '隐性'), ('有氧', '无氧'), ('分裂', '分化'), ('同化', '异化'),
                ('基因型', '表现型'), ('自养', '异养'), ('原核', '真核'),('经度', '纬度'), ('冷锋', '暖锋'), ('气旋', '反气旋'), ('上游', '下游'),('内力', '外力'), ('迎风坡', '背风坡'), ('民主', '专制'), ('革命', '改革'),('中央', '地方')
            ],
            "missing_penalty": 0.4,
            "redundant_penalty": 0.2,
            "antonym_penalty": 0.6  
        },
        "format": {
            "name": "题型限制",
            "words": {'填空', '多选', '单选', '判断', '简答', '作文', '短文'},
            "missing_penalty": 0.04,
            "redundant_penalty": 0.02
        }
    }

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(NLPService, cls).__new__(cls)
            cls._instance._init_lock = threading.Lock()
            cls._instance.is_ready = False
            cls._instance._load_model()
            cls._instance._load_stopwords()
            # 初始化时同步自定义词库
            cls._instance._sync_custom_words()
        return cls._instance

    def background_initialize(self, question_model, formula_model):
        """后台异步加载向量大矩阵，通过锁防止数据竞争"""
        with self._init_lock:
            if self.is_ready: return
            self.refresh_index(question_model)
            self.refresh_formula_index(formula_model)
            self.is_ready = True
            print(" [NLPService] 所有矩阵索引加载完毕，搜索引擎正式就绪并对外提供服务！")

    def get_health_status(self):
        """获取引擎的健康监控数据"""
        status = {
            "is_ready": self.is_ready,
            "device": self.device,
            "questions_count": len(self._corpus_data) if self._corpus_data else 0,
            "formulas_count": len(self._formula_data) if self._formula_data else 0,
            "memory_usage_mb": 0.0
        }
        mem = 0.0
        if self._corpus_tensor is not None:
            mem += (self._corpus_tensor.element_size() * self._corpus_tensor.nelement())
        if self._formula_tensor is not None:
            mem += (self._formula_tensor.element_size() * self._formula_tensor.nelement())
        status["memory_usage_mb"] = round(mem / 1024 / 1024, 2)
        return status

    def _sync_custom_words(self):
        """将逻辑词同步到 jieba，防止被切碎"""
        count = 0
        for cat in self.CATEGORY_CONFIG.values():
            for word in cat.get('words', []):
                jieba.add_word(word, freq=2000, tag='nz')
                count += 1
            for pair in cat.get('antonyms', []):
                jieba.add_word(pair[0], freq=2000, tag='nz')
                jieba.add_word(pair[1], freq=2000, tag='nz')
                count += 2
        print(f"[NLPService] 已锁定 {count} 个逻辑原子词，防止分词切碎")

    def _load_stopwords(self):
        """加载自定义停用词表"""
        if os.path.exists(self.STOPWORDS_PATH):
            try:
                with open(self.STOPWORDS_PATH, 'r', encoding='utf-8') as f:
                    # 过滤掉空行
                    self.stopwords = set([line.strip() for line in f if line.strip()])
                print(f"停用词表加载成功: {len(self.stopwords)} 个词")
            except Exception as e:
                logging.error(f"停用词加载失败: {e}")
        else:
            print("未找到 stopwords.txt，预处理将跳过停用词过滤")

    def clean_prefix(self, text):
        """
        统一清洗逻辑：彻底剔除题号前缀（包括数字、字母、中文数字、各种标点）
        """
        if not text: return ""
        # 增强正则：支持中文逗号 '，'、句号 '。' 以及各种粘连格式
        pattern = r'^\s*[\(（]?(\d+|[a-zA-Z]+|[一二三四五六七八九十百]+)[\)）]?[\.\、\．\:\：\,\，\s\-\—\s]+'
        cleaned = re.sub(pattern, '', text)
        return cleaned.strip() if cleaned.strip() else text

    def tokenize(self, text):
        """
        核心分词逻辑，返回 token 列表。复用于预处理和 BM25 索引。
        """
        if not text:
            return []
        # 1. 基础清洗 (保留汉字、英文字母、数字)
        text = self.clean_prefix(text).lower()
        words = jieba.cut(text)
        # --- 过滤停用词 + 提取核心 (只留汉字字母，排除数字) ---
        core_words = []
        for word in words:
            # A. 命中停用词，去掉
            if word in self.stopwords:
                continue
            # B. 排除纯数字题号残留
            if re.match(r'^\d+$', word):
                continue
            # C. 只保留核心字符
            cleaned_word = "".join(re.findall(r'[\u4e00-\u9fa5a-zA-Z0-9]', word))
            if cleaned_word:
                core_words.append(cleaned_word)

        if not core_words:
            fallback = "".join(re.findall(r'[\u4e00-\u9fa5a-zA-Z0-9]', text))
            if fallback:
                return [fallback]
        return core_words

    def standardize_text(self, text):
        """
        核心预处理管道拼接
        """
        return "".join(self.tokenize(text))

    def _determine_device(self):
        if torch.cuda.is_available():
            return "cuda"
        elif torch.backends.mps.is_available():
            return "mps"
        return "cpu"

    def _load_model(self):
        if self.model is not None:
            return
        print("正在初始化 NLP 引擎...")
        # 1. 配置设备
        self.device = self._determine_device()
        print(f"计算设备: {self.device.upper()}")
        # 2. 检查本地模型是否完整
        local_config_path = os.path.join(self.MODEL_PATH, 'config.json')
        is_local_run = False
        if os.path.exists(self.MODEL_PATH) and os.path.exists(local_config_path):
            print(f"检测到完整的本地模型，正在离线加载: {self.MODEL_PATH}")
            load_path = self.MODEL_PATH
            is_local_run = True
        else:
            print(f"本地未找到完整模型 (缺失 config.json)，准备从 HuggingFace 下载: {self.MODEL_NAME}")
            print(f"   (下载完成后将自动保存至: {self.MODEL_PATH})")
            load_path = self.MODEL_NAME
            is_local_run = False
        try:
            # 3. 加载模型
            self.model = SentenceTransformer(
                load_path,
                device=self.device,
                trust_remote_code=True,
                local_files_only=is_local_run,
                tokenizer_kwargs={"fix_mistral_regex": True}
            )
            # 4. 获取并保存模型维度
            self.embedding_dim = self.model.get_sentence_embedding_dimension()
            print(f"模型加载完毕 | 维度: {self.embedding_dim}")
            # 5. 如果是刚从网络下载的，保存为标准格式到本地
            if not is_local_run:
                print(f"正在将模型保存为标准格式: {self.MODEL_PATH} ...")
                # 这步会将杂乱的缓存文件转存为 clean 的 config.json + model.safetensors
                self.model.save(self.MODEL_PATH)
                print("模型已保存，下次启动将自动进入离线模式")
        except Exception as e:
            logging.error(f"模型加载失败: {e}")
            print("建议操作：请删除 model_cache_qwen 文件夹后重试，确保网络畅通。")
            raise e

    @staticmethod
    def clean_text(text):
        """保留用于辅助的旧清洗函数"""
        if not text: return ""
        text = str(text).lower()
        return re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9]', '', text)

    def encode(self, text):
        """单条文本向量化"""
        if not self.model or not text: return []
        #  使用标准化后的文本进行编码，保证存入向量库的是纯净语义
        std_text = self.standardize_text(text)
        with torch.no_grad():
            vector = self.model.encode(std_text, convert_to_numpy=True, normalize_embeddings=True)
        return vector.tolist()

    def refresh_index(self, app_context_model):
        """构建索引：从数据库加载数据"""
        print("正在构建向量索引矩阵...")
        try:
            all_questions = app_context_model.query.all()
            embeddings, metadata = [], []
            for q in all_questions:
                if not q.embedding: continue
                try:
                    emb_vec = json.loads(q.embedding)
                    if len(emb_vec) == self.embedding_dim:
                        embeddings.append(emb_vec)
                        metadata.append({
                            "id": q.id,
                            "question": q.question,
                            "std_q": q.std_q if q.std_q else self.standardize_text(q.question),
                            "answer": q.answer,
                            "options": q.options,
                            "reason": q.reason
                        })
                    else:
                        pass
                except:
                    continue

            if not embeddings:
                print(f"索引未构建：未发现符合 {self.embedding_dim} 维度的向量数据")
                print("请运行 rebuild_vectors.py 以根据新模型重刷数据库")
                return
            self._corpus_tensor = torch.tensor(embeddings, dtype=torch.float32).to(self.device)
            self._corpus_data = metadata
            
            # --- 增加构建 BM25 稀疏倒排索引 ---
            self._build_bm25_index()

            mem_size = self._corpus_tensor.element_size() * self._corpus_tensor.nelement()
            print(f"索引构建完成！有效数据: {len(metadata)} 条 (显存: {mem_size / 1024 / 1024:.2f} MB)")

        except Exception as e:
            logging.error(f"索引构建失败: {e}")

    def refresh_formula_index(self, formula_model):
        """构建公式索引矩阵：加载所有公式向量驻留显存/内存"""
        print("正在构建公式向量索引矩阵...")
        try:
            all_formulas = formula_model.query.all()
            embeddings, metadata = [], []
            for f in all_formulas:
                if not f.embedding: continue
                try:
                    emb_vec = json.loads(f.embedding)
                    if len(emb_vec) == self.embedding_dim:
                        embeddings.append(emb_vec)
                        f_dict = f.to_dict()
                        f_dict['grade'] = f.grade  # to_dict中遗漏了grade，需手动补齐
                        metadata.append(f_dict)
                except:
                    continue

            if not embeddings:
                print("公式索引未构建：无有效向量数据")
                return
            self._formula_tensor = torch.tensor(embeddings, dtype=torch.float32).to(self.device)
            self._formula_data = metadata
            
            mem_size = self._formula_tensor.element_size() * self._formula_tensor.nelement()
            print(f"公式索引构建完成！有效数据: {len(metadata)} 条 (显存: {mem_size / 1024 / 1024:.2f} MB)")
        except Exception as e:
            logging.error(f"公式索引构建失败: {e}")

    def search_formulas(self, query_text, category="", grade="", top_k=5, threshold=0.5):
        """基于常驻缓存矩阵进行公式语义搜索"""
        if self.model is None or self._formula_tensor is None or not self._formula_data:
            return []
            
        cleaned_query = self.clean_prefix(query_text)
        std_query = self.standardize_text(cleaned_query)
        query_vec = self.encode(std_query) if std_query else self.encode(query_text)
        if not query_vec: return []
            
        query_tensor = torch.tensor(query_vec, dtype=torch.float32).to(self.device)
        scores = util.cos_sim(query_tensor, self._formula_tensor)[0]
        
        valid_indices = torch.where(scores >= threshold)[0]
        results = []
        for idx in valid_indices:
            idx_item = idx.item()
            f_data = self._formula_data[idx_item]
            if category and f_data.get('category') != category: continue
            if grade and (grade not in (f_data.get('grade') or "")): continue
                
            results.append({**f_data, 'score': round(scores[idx_item].item(), 4)})
            
        return sorted(results, key=lambda x: x['score'], reverse=True)[:top_k]

    def _build_bm25_index(self):
        """构建全量 BM25 倒排索引"""
        print("正在构建 BM25+ 倒排索引...")
        self._bm25_idf = {}
        self._bm25_inverted = {}
        self._bm25_doc_lens = []
        
        N = len(self._corpus_data)
        if N == 0:
            return
            
        total_len = 0
        df = {} # word -> doc count
        
        for idx, item in enumerate(self._corpus_data):
            # 将原始题目进行 tokenize
            tokens = self.tokenize(item.get('question', ''))
            doc_len = len(tokens)
            self._bm25_doc_lens.append(doc_len)
            total_len += doc_len
            
            # 统计词频
            tf = {}
            for t in tokens:
                tf[t] = tf.get(t, 0) + 1
                
            # 更新 df 和 inverted matrix
            for t, freq in tf.items():
                if t not in self._bm25_inverted:
                    self._bm25_inverted[t] = {}
                self._bm25_inverted[t][idx] = freq
                df[t] = df.get(t, 0) + 1
                
        self._bm25_avgdl = total_len / N if N > 0 else 0
        
        # 计算 IDF, 采用标准的 Robertson-Sparck Jones IDF 对取正公式
        for t, count in df.items():
            # 加平滑处理避免负数
            idf = math.log(((N - count + 0.5) / (count + 0.5)) + 1)
            self._bm25_idf[t] = idf
        
        # 构建 std_q -> index 哈希映射，供精确匹配 O(1) 查找
        self._std_q_map = {}
        for idx, item in enumerate(self._corpus_data):
            sq = item.get('std_q')
            if sq:
                self._std_q_map[sq] = idx
            
        print(f"BM25+ 索引构建完成，词表大小: {len(self._bm25_idf)} | 精确匹配表: {len(self._std_q_map)}")

    # --- 防呆闲聊关键词黑名单 ---
    _闲聊词黑名单 = [
        # 问候/身份类
        '你是谁', '你叫什么', '你好', '在吗', '你是机器人', '你是AI',
        # 闲聊类
        '今天天气', '天气怎样', '吃什么', '外卖', '好吃的', '推荐餐厅',
        '几点了', '现在时间', '讲个笑话', '唱首歌', '聊聊天',
        '无聊', '陪我', '谢谢', '再见', '拜拜', '晚安', '早安',
        # 敏感/无关
        '帮我写作业', '代写', '枪手',
    ]

    def validate_input(self, raw_text):
        """
        防呆校验：智能剥离礼貌用语，拦截乱码、过短输入、非学术闲聊
        返回 (是否有效: bool, 拦截原因: str | None)
        """
        if not raw_text or not raw_text.strip():
            return False, "输入为空"

        # 1. 智能剥离句首与句尾的礼貌与闲聊问候词
        前缀正则 = r'^(你好|您好|请问|请|麻烦问一下|老师好|求助)[\s，,。！!？?]*'
        核心文本 = re.sub(前缀正则, '', raw_text.strip())
        后缀正则 = r'[\s，,。！!？?]*(谢谢|谢谢你|谢谢哈|多谢|感恩|非常感谢)$'
        核心文本 = re.sub(后缀正则, '', 核心文本).strip()

        # --- 第一层：最小有效长度判定 ---
        # 提取中文字符、英文单词/变量列表、数字、常用数学运算符
        中文字符列表 = re.findall(r'[\u4e00-\u9fa5]', 核心文本)
        英文单词列表 = re.findall(r'[a-zA-Z]+', 核心文本)
        数字列表 = re.findall(r'\d+', 核心文本)
        数学符号列表 = re.findall(r'[\+\-\*\/\=\>\<\|\&\~\^\%\√\\π]', 核心文本)
        有效字符总数 = len(中文字符列表) + len(英文单词列表) + len(数字列表) + len(数学符号列表)

        # 门槛设定为 4，确保短题目/公式不过度误杀
        if 有效字符总数 < 4:
            return False, "输入内容过短，无法识别为有效题目（若为公式请补充完整）"

        # --- 第二层：乱码检测 (包含常见数学运算符与科学符号保护) ---
        # 保留了 + * / = > < ^ % 根号 等常用科学符号以及基本汉字、英文字母、数字和标点符号，将其余当做乱码
        异常乱码字符 = re.sub(r'[\s\u4e00-\u9fa5a-zA-Z0-9，。？！、；：""''（）【】《》…—\-\.\?\!\,\;\:\"\'\(\)\[\]\+\*\/\=\>\<\|\&\~\^\%\√\\π]', '', 核心文本)
        if len(核心文本) > 0 and len(异常乱码字符) / len(核心文本) > 0.5:
            return False, "输入包含大量异常乱码字符，无法解析"

        # 连续无意义字母的辅音堆叠检测，引入 y 作为半元音
        连续英文字符 = re.findall(r'[a-z]{6,}', 核心文本.lower())
        for 英文词 in 连续英文字符:
            元音字符数 = sum(1 for 字符 in 英文词 if 字符 in 'aeiouy')
            元音比例 = 元音字符数 / len(英文词)
            if 元音比例 < 0.15:
                return False, "输入包含无意义乱码内容"

        # --- 第三层：非学术闲聊拦截 ---
        # 保护性：如果带有明显的计算特征（包含数字或基础数学/逻辑关系运算符），则跳过闲聊判断
        包含数字 = bool(re.search(r'\d+', 核心文本))
        包含运算符号 = bool(re.search(r'[\+\-\*\/\=\>\<]', 核心文本))
        if not (包含数字 or 包含运算符号):
            处理后小写文本 = 核心文本.lower().strip()
            for 闲聊词 in self._闲聊词黑名单:
                if 闲聊词 in 处理后小写文本:
                    # 如果文本较长，通常有特定长句描述，不直接一刀切
                    if len(处理后小写文本) < 25:
                        return False, f"输入内容与学科无关（检测到闲聊关键词：{闲聊词}）"

        return True, None

    def verify_match_quality(self, user_query, candidate_question, original_score):
        """
        对向量搜索的结果进行关键词层面的二次校验 (分层级动态惩罚版)
        :param user_query: 用户输入的原始文本
        :param candidate_question: 数据库匹配到的原始题目
        :param original_score: 向量匹配的原始得分 (0.0 - 1.0)
        :return: 修正后的最终得分
        """
        # --- A. 准备数据 ---
        query_words = set(jieba.lcut_for_search(user_query))
        candidate_words = set(jieba.lcut_for_search(candidate_question))
        # --- B. 定义分层级惩罚配置 ---
        category_config = self.CATEGORY_CONFIG
        total_penalty = 0.0
        # --- C. 遍历配置进行校验 ---
        for cat_key, config in category_config.items():
            target_words = config.get("words", [])
            # 检查每一个敏感词
            for word in target_words:
                if word in query_words and word not in candidate_words:
                    penalty = config["missing_penalty"]
                    total_penalty += penalty
                    print(f"[{config['name']}] 属性缺失: 用户要求[{word}] -> 扣分 {penalty}")
                elif word not in query_words and word in candidate_words:
                    penalty = config["redundant_penalty"]
                    total_penalty += penalty
                    print(f"[{config['name']}] 属性冗余: 题库包含[{word}] -> 扣分 {penalty}")
                    
            # 检查互斥反义词对
            antonyms = config.get("antonyms", [])
            for w1, w2 in antonyms:
                if w1 in candidate_words and w2 in query_words and w2 not in candidate_words:
                    penalty = config.get("antonym_penalty", 0.6)
                    total_penalty += penalty
                    print(f"[{config['name']}] 反义词冲突: 题库有[{w1}]但用户查[{w2}] -> 扣分 {penalty}")
                elif w2 in candidate_words and w1 in query_words and w1 not in candidate_words:
                    penalty = config.get("antonym_penalty", 0.6)
                    total_penalty += penalty
                    print(f"[{config['name']}] 反义词冲突: 题库有[{w2}]但用户查[{w1}] -> 扣分 {penalty}")
        # --- D. 关键词重合度 (覆盖率) ---
        intersection = query_words & candidate_words
        if len(query_words) > 0:
            coverage = len(intersection) / len(query_words)
        else:
            coverage = 0
        # --- E. 最终分数融合 ---
        # 公式：(向量分 * 0.93) + (覆盖率 * 0.07) - 总惩罚
        base_score = (original_score * 0.93) + (coverage * 0.07)
        final_score = base_score - total_penalty
        # 限制范围在 0.0 到 1.0 之间
        final_score = max(0.0, min(1.0, final_score))
        print(
            f"校验详情 | 原始分:{original_score:.4f} | 覆盖率:{coverage:.4f} | 惩罚:-{total_penalty:.4f} | 最终:{final_score:.4f}")
        return final_score

    def _bm25_plus_search(self, query_tokens, top_k=20):
        """执行 BM25+ 召回"""
        if not self._bm25_doc_lens or self._bm25_avgdl == 0:
            return []
            
        scores = {}  # 每个文档的总 BM25 分数
        for q in set(query_tokens):  # 去重
            if q not in self._bm25_inverted:
                continue
            idf = self._bm25_idf.get(q, 0)
            for doc_idx, freq in self._bm25_inverted[q].items():
                doc_len = self._bm25_doc_lens[doc_idx]
                numerator = freq * (self._BM25_K1 + 1)
                denominator = freq + self._BM25_K1 * (
                    1 - self._BM25_B + self._BM25_B * (doc_len / self._bm25_avgdl)
                )
                # BM25+ 的 delta 项下限保护
                q_score = idf * (numerator / denominator + self._BM25_DELTA)
                scores[doc_idx] = scores.get(doc_idx, 0) + q_score
                
        # 提取 top_k 
        sorted_hits = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
        return sorted_hits

    def _rrf_merge(self, bm25_hits, emb_hits, k=20):
        """
        RRF (Reciprocal Rank Fusion) 融合
        bm25_hits: [(doc_idx, bm25_score), ...] 已经按分数降序
        emb_hits:  [(doc_idx, emb_score), ...]  已经按分数降序
        """
        rrf_scores = {}
        
        for rank, (doc_idx, _) in enumerate(bm25_hits):
            rrf_scores[doc_idx] = rrf_scores.get(doc_idx, 0) + 1.0 / (k + rank + 1)
            
        for rank, (doc_idx, _) in enumerate(emb_hits):
            rrf_scores[doc_idx] = rrf_scores.get(doc_idx, 0) + 1.0 / (k + rank + 1)
            
        # 按照 RRF score 排序返回最终结果
        final_sorted = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        return final_sorted

    def search_best_match(self, query_text, threshold=0.80):
        """标准化双路召回搜索 + RRF融合"""
        if self.model is None or self._corpus_tensor is None or len(self._corpus_data) == 0:
            return None, 0
            
        # 1. 解析查询词
        query_tokens = self.tokenize(query_text)
        std_query = "".join(query_tokens)

        # 快速路径：O(1) 精确匹配，跳过全部向量与 BM25 计算
        if std_query in self._std_q_map:
            return self._corpus_data[self._std_q_map[std_query]], 1.0
        
        # 2. 向量化运算 (Embedding Top-K)
        with torch.no_grad():
            query_emb = self.model.encode(std_query, convert_to_tensor=True, device=self.device)
        cosine_scores = util.cos_sim(query_emb, self._corpus_tensor)[0]
        
        top_k = min(self._RECALL_TOP_K, len(self._corpus_data))
        emb_topk_val, emb_topk_idx = torch.topk(cosine_scores, top_k)
        emb_hits = [(idx.item(), score.item()) for idx, score in zip(emb_topk_idx, emb_topk_val)]
        
        # 3. BM25+ 稀疏查询 (BM25 Top-K)
        bm25_hits = self._bm25_plus_search(query_tokens, top_k=top_k)
        
        # 4. RRF 融合
        final_hits = self._rrf_merge(bm25_hits, emb_hits, k=self._RRF_K)
        if not final_hits:
            return None, 0
            
        # 5. 复合置信度：重构 RRF 与 Embedding 分数的融合逻辑
        best_idx, rrf_score = final_hits[0]
        candidate = self._corpus_data[best_idx]
        best_emb_score = cosine_scores[best_idx].item()
        
        # RRF 归一化到 [0, 1]（理论最大值 = 双路都排 Top-1）
        max_rrf =  2/ (self._RRF_K + 1)
        rrf_confidence = min(rrf_score / max_rrf, 1.0)
        
        # 如果向量分数极低（<0.75），说明题库中根本没有相关题，拒绝 RRF 提分
        if best_emb_score < 0.75:
            confidence = best_emb_score
        else:
            # 基础分为向量绝对语义分，如果 RRF 排名高，给予最高 0.1 的额外置信度奖励
            confidence = min(1.0, best_emb_score + (rrf_confidence * 0.1))
        
        # 双路对比日志
        bm25_top = bm25_hits[0][0] if bm25_hits else -1
        emb_top = emb_hits[0][0]
        print(f"[双路召回] BM25 Top1: idx={bm25_top} | Emb Top1: idx={emb_top} | RRF Winner: idx={best_idx} | emb={best_emb_score:.4f} rrf_conf={rrf_confidence:.4f} -> confidence={confidence:.4f}")
            
        if confidence >= threshold:
            return candidate, confidence
            
        return None, 0
    def add_to_index(self, question, embedding, answer, reason, options=None):
        """热更新索引"""
        if self.model is None: return
        # 1. 构建元数据
        new_metadata = {
            "id": None,
            "question": question,
            "std_q": self.standardize_text(question),
            "answer": answer,
            "options": options,
            "reason": reason
        }
        # 2. 更新矩阵和元数据
        new_vec_tensor = torch.tensor([embedding], dtype=torch.float32).to(self.device)
        if self._corpus_tensor is None:
            self._corpus_tensor = new_vec_tensor
            self._corpus_data = [new_metadata]
        else:
            self._corpus_tensor = torch.cat([self._corpus_tensor, new_vec_tensor], dim=0)
            self._corpus_data.append(new_metadata)
            
        # 3. 热更新 BM25+ (增量更新，避免全局重建)
        new_idx = len(self._corpus_data) - 1
        tokens = self.tokenize(question)
        doc_len = len(tokens)
        self._bm25_doc_lens.append(doc_len)
        
        tf = {}
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1
            
        for t, freq in tf.items():
            if t not in self._bm25_inverted:
                self._bm25_inverted[t] = {}
            self._bm25_inverted[t][new_idx] = freq
            # 近似: 假设增量对全局 IDF 影响极小，暂时跳过全量重新计算 IDF 和 avgdl（提升热插入性能）。
            if t not in self._bm25_idf:
                self._bm25_idf[t] = 1.0  # 新词赋予一个基础 IDF
                
        # 更新 avgdl
        N = len(self._corpus_data)
        if N > 0:
            self._bm25_avgdl = ((self._bm25_avgdl * (N - 1)) + doc_len) / N

        # 同步精确匹配哈希表
        sq = new_metadata.get('std_q')
        if sq:
            self._std_q_map[sq] = new_idx
            
        print(f"索引热更新成功 | 当前矩阵规模: {self._corpus_tensor.shape[0]} | BM25同步完毕")

nlp_engine = NLPService()