import json
from datetime import datetime
from json import JSONDecodeError

import requests
import time
from typing import Dict, Optional

from sqlalchemy.exc import IntegrityError

from configs import dify_config
from core.rag.retrieval.retrieval_methods import RetrievalMethod
from libs.login import current_user
from models import Dataset, Document, Account, DatasetProcessRule, DocumentSegment, db
from services.auth.unidtai.unidtai import UnidtaiAuth
import core.rag.models.document as RagModel


class RagService:

    def __init__(self):
        pass

    @staticmethod
    def create_dataset(dataset_id, name, description, account):
        payload = {
            "name": name,
            "description": description,
            "uid": dataset_id
        }
        url = RagService.get_url("/admin-api/ai-repo/rag/integration/kb")
        RagService.request(url, "post", payload=payload,
                           headers=RagService.get_request_headers(account))

    @staticmethod
    def update_dataset(dataset_id, name, description, account):
        payload = {
            "uid": dataset_id,
            "name": name,
            "description": description,
        }
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}")
        RagService.request(url, "put", payload=payload,
                           headers=RagService.get_request_headers(account))

    @staticmethod
    def delete_dataset(dataset_id, account):
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}")
        RagService.request(url, "delete",
                           headers=RagService.get_request_headers(account))

    @staticmethod
    def get_dataset_page(page, per_page, ids, search, account):
        params = {
            "pageNo": page,
            "pageSize": per_page,
            "uids": ids,
            "name": search
        }
        url = RagService.get_url("/admin-api/ai-repo/rag/integration/kb")
        resp = RagService.request(url, "get", params=params,
                                  headers=RagService.get_request_headers(account))
        records = [RagDataConvertService.convert_dataset(dataset, account) for dataset in resp['records']]
        records = RagDataConvertService.set_position(1 + (page - 1) * per_page, records)
        return records, resp['total']

    @staticmethod
    def get_dataset(dataset_id, account):
        # 本地有知识库直接从本地获取
        dataset = db.session.query(Dataset).filter(Dataset.id == dataset_id).first()
        if dataset:
            return dataset
        # 本地没有从远程获取，并保存到本地
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}")
        resp = RagService.request(url, "get",
                                  headers=RagService.get_request_headers(account))
        dataset = RagDataConvertService.convert_dataset(resp, account)

        # 是自己的才保存
        if not dataset.readonly:
            db.session.add(dataset)
            try:
                db.session.flush()
                db.session.commit()
            except IntegrityError as e:
                # 考虑到并发，数据库可能已有数据
                db.session.rollback()

        return dataset

    @staticmethod
    def get_document_page(page, per_page, dataset_id, search, account):
        params = {
            "pageNo": page,
            "pageSize": per_page,
            "kbUid": dataset_id,
            "filename": search
        }
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs")
        resp = RagService.request(url, "get", params=params,
                                  headers=RagService.get_request_headers(account))
        records = [RagDataConvertService.convert_document(document, account) for document in resp['records']]
        records = RagDataConvertService.set_position(1 + (page - 1) * per_page, records)
        return records, resp['total']

    @staticmethod
    def get_document(dataset_id, document_id, account):
        if dataset_id:
            url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/{document_id}")
        else:
            url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/docs/{document_id}")

        resp = RagService.request(url, "get",
                                  headers=RagService.get_request_headers(account))
        return RagDataConvertService.convert_document(resp, account)

    @staticmethod
    def get_document_batch(dataset_id, batch, account):
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/batch/{batch}")
        resp = RagService.request(url, "get",
                                  headers=RagService.get_request_headers(account))
        records = [RagDataConvertService.convert_document(document, account) for document in resp]
        records = RagDataConvertService.set_position(1, records)
        return records

    @staticmethod
    def delete_document(dataset_id, document_id, account):
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/{document_id}")
        resp = RagService.request(url, "delete",
                                  headers=RagService.get_request_headers(account))

    @staticmethod
    def delete_documents(dataset_id, document_ids, account):
        params = {
            "docIds": document_ids,
        }
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs")
        resp = RagService.request(url, "delete", params=params,
                                  headers=RagService.get_request_headers(account))

    @staticmethod
    def get_segment_page(page, per_page, dataset_id, document_id, search, account):
        params = {
            "pageNo": page,
            "pageSize": per_page,
            "content": search
        }
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/{document_id}/chunks")
        resp = RagService.request(url, "get", params=params,
                                  headers=RagService.get_request_headers(account))
        records = [RagDataConvertService.convert_segment(segment, account) for segment in resp['records']]
        records = RagDataConvertService.set_position(1 + (page - 1) * per_page, records)
        return records, resp['total']

    @staticmethod
    def get_segment(dataset_id, document_id, segment_id, account):
        url = RagService.get_url(
            f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/{document_id}/chunks/{segment_id}")
        resp = RagService.request(url, "get",
                                  headers=RagService.get_request_headers(account))
        return RagDataConvertService.convert_segment(resp, account)

    @staticmethod
    def create_segment(dataset_id, document_id, content, tags, account):
        payload = {
            "content": content,
            "labels": tags,
        }
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/{document_id}/chunks")
        RagService.request(url, "post", payload=payload,
                           headers=RagService.get_request_headers(account))

    @staticmethod
    def update_segment(dataset_id, document_id, chunk_id, content, tags, account):
        payload = {
            "content": content,
            "labels": tags,
        }
        url = RagService.get_url(
            f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/{document_id}/chunks/{chunk_id}")
        RagService.request(url, "put", payload=payload,
                           headers=RagService.get_request_headers(account))

    @staticmethod
    def delete_segment(dataset_id, document_id, chunk_id, account):
        url = RagService.get_url(
            f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/{document_id}/chunks/{chunk_id}")
        RagService.request(url, "delete",
                           headers=RagService.get_request_headers(account))

    @staticmethod
    def delete_segment_batch(dataset_id, document_id, chunk_ids, account):
        params = {
            "chunkIds": chunk_ids,
        }
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/{document_id}/chunks")
        RagService.request(url, "delete", params=params,
                           headers=RagService.get_request_headers(account))

    @staticmethod
    def get_file_upload_url(dataset_id, filename, account):
        payload = {
            "filename": filename,
            "kbUid": dataset_id
        }
        url = RagService.get_url(f"/admin-api/ai-repo/rag/integration/kb/{dataset_id}/docs/upload")
        resp = RagService.request(url, "post", payload=payload,
                                  headers=RagService.get_request_headers(account))
        return resp

    @staticmethod
    def submit_dataset_document(dataset_id, file_list, max_tokens, chunk_overlap, account):
        key_mapping = {
            "name": "filename",
            "key": "key"
        }
        payload = {
            "kbUid": dataset_id,
            "docs": [{key_mapping.get(k, k): v for k, v in file_detail.dict().items()} for file_detail in file_list],
            "chunkSize": max_tokens,
            "chunkOverlap": chunk_overlap,
        }
        url = RagService.get_url("/admin-api/ai-repo/rag/knowledge-base/doc/import/s3")
        resp = RagService.request(url, "post", payload=payload,
                                  headers=RagService.get_request_headers(account))
        return [], resp['batch']

    @staticmethod
    def knowledge_retrieval(dataset_ids, query, retrieval_method, top_k, score_threshold, account):
        params = {
            "query": query,
            "kbUids": dataset_ids,
            "topK": top_k,
            "topKThreshold": score_threshold,
            "isEmbeddingSearch": False if retrieval_method == RetrievalMethod.FULL_TEXT_SEARCH else True,
            "isKeywordSearch": False if retrieval_method == RetrievalMethod.SEMANTIC_SEARCH else True,
        }
        url = RagService.get_url("/admin-api/ai-repo/rag/integration/kb/knowledge-retrieval")
        resp = RagService.request(url, "get", params=params,
                                  headers=RagService.get_request_headers(account))
        documents = [RagDataConvertService.convert_retrieval_document(doc) for doc in resp["answer"]["doc"]]
        return documents

    @staticmethod
    def request(url: str, method: str, params: dict = None, payload: dict = None, headers: dict = None):
        try:
            response = requests.request(method=method, url=url, params=params, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()

            if data.get('code') == 0 and 'data' in data:
                return data['data']
            else:
                raise Exception(f"请求失败: {data.get('msg', '未知错误')}")

        except requests.exceptions.RequestException as e:
            raise e

    @staticmethod
    def get_request_headers(account):
        token = UnidtaiAuth.get_login_token(account.email)
        return {'Authorization': f'Bearer {token}'}

    @staticmethod
    def get_url(url: str):
        return dify_config.UNIDTAI_BASE_API + url


class RagDataConvertService:

    def __init__(self):
        pass

    @staticmethod
    def set_position(start, items):
        position = max(1, start)
        for item in items:
            item.position = position
            position += 1
        return items

    @staticmethod
    def convert_dataset(original_data, account):
        dataset = RagDataset(
            id=str(original_data.get("uid")),
            tenant_id=account.current_tenant_id,  # 必填字段，需要外部传入
            name=original_data.get("name"),
            description=original_data.get("description"),
            provider=original_data.get("provider", "vendor"),  # 默认值为 "vendor"
            permission="only_me",
            data_source_type="upload_file",
            indexing_technique="high_quality",
            # index_struct 字段一般在后续通过业务逻辑生成，这里暂不赋值
            created_by=account.id if not original_data.get("shared") else None,
            created_at=datetime.fromtimestamp(original_data.get("createTime") / 1000),
            updated_by=None,
            updated_at=datetime.fromtimestamp(original_data.get("updateTime") / 1000),
            embedding_model=original_data.get("embeddingModel"),
            embedding_model_provider="openai_api_compatible",
            collection_binding_id=None,
            retrieval_model=RagDataset.DEFAULT_RETRIEVAL_MODEL,
            doc_num=original_data.get("docNum"),
            word_num=original_data.get("wordNum"),
            chunk_num=original_data.get("chunkNum"),
            readonly=original_data.get("shared"),
        )

        if dataset:
            return dataset

        # 创建一个默认值字典，包含所有dataset_detail_fields中的字段
        converted_data = {
            "id": original_data.get("uid"),  # 转换为字符串
            "name": original_data.get("name"),
            "description": original_data.get("description"),
            "provider": "vendor",  # 假设一个默认值
            "permission": "private" if not original_data.get("shared") else "public",
            "data_source_type": "upload_file",  # 假设一个默认值
            "indexing_technique": "high_quality",  # 假设一个默认值
            "app_count": 0,  # 假设一个默认值
            "document_count": original_data.get("docNum"),  # 假设一个默认值
            "word_count": original_data.get("wordNum"),  # 假设一个默认值
            "created_by": None,
            "created_at": datetime.fromtimestamp(original_data.get("createTime") / 1000),  # 转换毫秒时间戳
            "updated_by": None,  # 假设更新者与创建者相同
            "updated_at": datetime.fromtimestamp(original_data.get("updateTime") / 1000),  # 转换毫秒时间戳
            "embedding_model": original_data.get("embeddingModel"),
            "embedding_model_provider": "openai_api_compatible",  # 假设一个默认值
            "embedding_available": True if original_data.get("embeddingModel") else False,
            "retrieval_model_dict": {
                "retrieval_model_dict": {
                    "search_method": "semantic_search",
                    "reranking_enable": False,
                    "reranking_mode": None,
                    "reranking_model": {
                        "reranking_provider_name": "",
                        "reranking_model_name": ""
                    },
                    "weights": None,
                    "top_k": 3,
                    "score_threshold_enabled": False,
                    "score_threshold": 0.5
                }
            },  # 需要根据实际情况填充
            "tags": [],  # 需要根据实际情况填充
            "doc_form": "text_model",  # 假设一个默认值
            "external_knowledge_info": {
                "external_knowledge_id": None,
                "external_knowledge_api_id": None,
                "external_knowledge_api_name": None,
                "external_knowledge_api_endpoint": None
            },  # 需要根据实际情况填充
            "external_retrieval_model": {
                "top_k": 3,
                "score_threshold": 0.5,
                "score_threshold_enabled": False
            },  # 需要根据实际情况填充
            "partial_member_list": []
        }

        return converted_data

    # 0-无需处理; 1-待处理; 2-处理中; 3-处理完成; 99-异常
    document_status_mapping = {
        0: "waiting",
        1: "waiting",
        2: "indexing",
        3: "completed",
        99: "error"
    }

    @staticmethod
    def convert_document(original_data, account):
        # 创建一个默认值字典，包含所有目标格式中的字段
        converted_data = {
            "id": str(original_data.get("id")),  # 转换为字符串
            "tenant_id": account.current_tenant_id,
            "dataset_id": original_data.get("kbUid"),
            "position": 1,  # 假设一个默认值，可能需要根据实际情况调整
            "data_source_type": "upload_file",  # 假设数据源类型为文件
            "data_source_info": {
                "upload_file_id": str(original_data.get("id"))
            },
            "data_source_detail_dict": {
                "upload_file": {
                    "id": str(original_data.get("id")),
                    "name": original_data.get("filename"),
                    "size": original_data.get("fileSize"),
                    "extension": original_data.get("fileSuffix"),
                    "mime_type": original_data.get("fileMimeType"),
                    "created_by": None,
                    "created_at": datetime.fromtimestamp(original_data.get("uploadTime") / 1000),
                }
            },
            "dataset_process_rule_id": str(original_data.get("id")),  # 假设使用id作为处理规则ID
            "name": original_data.get("filename"),
            "created_from": "web",  # 假设文档是通过上传创建的
            "created_by": None,
            "created_at": datetime.fromtimestamp(original_data.get("uploadTime") / 1000),  # 转换毫秒时间戳
            "tokens": 0,  # 假设一个默认值，可能需要根据实际情况计算
            "indexing_status": RagDataConvertService.document_status_mapping.get(original_data.get("chunkStatus"),
                                                                                 "error"),
            "error": None,  # 假设没有错误
            "enabled": True,  # 假设文档是启用的
            "disabled_at": None,  # 假设文档未被禁用
            "disabled_by": None,  # 假设文档未被禁用
            "archived": False,  # 假设文档未被归档
            "display_status": "available",  # 假设一个默认显示状态
            "word_count": original_data.get("wordNum"),  # 假设一个默认值，可能需要根据实际情况计算
            "hit_count": 0,  # 假设一个默认值
            "doc_form": "text_model",
            "doc_language": "Chinese",
            "completed_segments": original_data.get("chunkNum") if original_data.get("chunkStatus") == 3 else None,
            "total_segments": original_data.get("chunkNum") if original_data.get("chunkStatus") == 3 else None,
            "file_size": original_data.get("fileSize"),
            "file_suffix": original_data.get("fileSuffix"),
            "file_mime_type": original_data.get("fileMimeType"),
            "chunk_num": original_data.get("chunkNum"),
            "chunk_size": original_data.get("chunkSize"),
            "chunk_overlap": original_data.get("chunkOverlap"),
            "readonly": original_data.get("shared"),
        }
        return RagDocument.from_dict(converted_data)

    @staticmethod
    def build_document(
            dataset: Dataset,
            process_rule_id: str,
            data_source_type: str,
            document_form: str,
            document_language: str,
            data_source_info: dict,
            created_from: str,
            position: int,
            account: Account,
            name: str,
            batch: str,
    ):
        document = RagDocument(
            tenant_id=dataset.tenant_id,
            dataset_id=dataset.id,
            position=position,
            data_source_type=data_source_type,
            data_source_info=json.dumps(data_source_info),
            dataset_process_rule_id=process_rule_id,
            batch=batch,
            name=name,
            created_from=created_from,
            created_by=account.id,
            doc_form=document_form,
            doc_language=document_language,
        )
        return document

    @staticmethod
    def convert_segment(original_data, account):
        converted_data = {
            "id": str(original_data.get("id")),
            "tenant_id": account.current_tenant_id,
            "dataset_id": original_data.get("kbUid"),
            "document_id": str(original_data.get("docId")),
            "position": 1,
            "content": original_data.get("content"),
            "answer": None,
            "word_count": len(original_data.get("content")),
            "tokens": None,
            "keywords": original_data.get("labels"),
            "index_node_id": None,
            "index_node_hash": None,
            "hit_count": 0,
            "enabled": True,
            "disabled_at": None,
            "disabled_by": None,
            "status": "completed",
            "created_by": None,
            "created_at": datetime.fromtimestamp(original_data.get("createTime") / 1000),
            "updated_by": None,
            "updated_at": datetime.fromtimestamp(original_data.get("updateTime") / 1000),
            "indexing_at": None,
            "completed_at": datetime.fromtimestamp(original_data.get("createTime") / 1000),
            "error": None,
            "stopped_at": None,
            "readonly": original_data.get("shared"),
        }

        return RagSegment.from_dict(converted_data)

    @staticmethod
    def convert_retrieval_document(original_data):
        return RagModel.Document(
            page_content=original_data.get("text"),
            metadata={
                "title": original_data.get("source"),
                "score": original_data.get("rerank_score"),
                "dataset_id": original_data.get("document").get("kbUid"),
                "dataset_name": original_data.get("document").get("kbName"),
                "path": original_data.get("document_url"),
                "document": original_data.get("document")
            }
        )


class RagDataset(Dataset):
    DEFAULT_RETRIEVAL_MODEL = {
        "reranking_enable": True,
        "reranking_mode": "weighted_score",
        "reranking_model": {
            "reranking_model_name": "",
            "reranking_provider_name": ""
        },
        "score_threshold": 0,
        "score_threshold_enabled": True,
        "search_method": "hybrid_search",
        "top_k": 2,
        "weights": {
            "keyword_setting": {
                "keyword_weight": 0.3
            },
            "vector_setting": {
                "embedding_model_name": "",
                "embedding_provider_name": "",
                "vector_weight": 0.7
            },
            "weight_type": "customized"
        }
    }

    def __init__(self, *args, **kwargs):
        # 提取 RagDataset 特有的属性
        self.doc_num = kwargs.pop('doc_num', 0)
        self.word_num = kwargs.pop('word_num', 0)
        self.chunk_num = kwargs.pop('chunk_num', 0)
        self.readonly = kwargs.pop('readonly', False)

        # 调用父类的初始化方法
        super().__init__(*args, **kwargs)

    @property
    def dataset_keyword_table(self):
        return None

    @property
    def index_struct_dict(self):
        return json.loads(self.index_struct) if self.index_struct else None

    @property
    def external_retrieval_model(self):
        default_retrieval_model = {
            "top_k": 2,
            "score_threshold": 0.0,
        }
        return self.retrieval_model or default_retrieval_model

    @property
    def created_by_account(self):
        return None

    @property
    def latest_process_rule(self):
        return None

    @property
    def document_count(self):
        return self.doc_num

    @property
    def available_document_count(self):
        return self.doc_num

    @property
    def available_segment_count(self):
        return self.chunk_num

    @property
    def word_count(self):
        return self.word_num

    @property
    def doc_form(self):
        return "text_model"

    @property
    def retrieval_model_dict(self):
        return self.retrieval_model or RagDataset.DEFAULT_RETRIEVAL_MODEL

    @property
    def tags(self):
        return []

    @property
    def external_knowledge_info(self):
        if self.provider != "external":
            return None
        return {
            "external_knowledge_id": None,
            "external_knowledge_api_id": None,
            "external_knowledge_api_name": None,
            "external_knowledge_api_endpoint": None,
        }

    @staticmethod
    def gen_collection_name_by_id(dataset_id: str) -> str:
        normalized_dataset_id = dataset_id.replace("-", "_")
        return f"Vector_index_{normalized_dataset_id}_Node"


class RagDocument(Document):

    def __init__(self, *args, **kwargs):
        # 提取 RagDocument 特有的属性
        self.file_size = kwargs.pop('file_size', 0)
        self.file_suffix = kwargs.pop('file_suffix', '')
        self.file_mime_type = kwargs.pop('file_mime_type', '')
        self.chunk_num = kwargs.pop('chunk_num', 0)
        self.chunk_size = kwargs.pop('chunk_size', 0)
        self.chunk_overlap = kwargs.pop('chunk_overlap', 0)
        self.readonly = kwargs.pop('readonly', False)

        # 调用父类的初始化方法
        super().__init__(*args, **kwargs)

    @property
    def display_status(self):
        status = None
        if self.indexing_status == "waiting":
            status = "queuing"
        elif self.indexing_status not in {"completed", "error", "waiting"} and self.is_paused:
            status = "paused"
        elif self.indexing_status in {"parsing", "cleaning", "splitting", "indexing"}:
            status = "indexing"
        elif self.indexing_status == "error":
            status = "error"
        elif self.indexing_status == "completed" and not self.archived and self.enabled:
            status = "available"
        elif self.indexing_status == "completed" and not self.archived and not self.enabled:
            status = "disabled"
        elif self.indexing_status == "completed" and self.archived:
            status = "archived"
        return status

    @property
    def data_source_info_dict(self):
        if self.data_source_info:
            try:
                data_source_info_dict = json.loads(self.data_source_info)
            except JSONDecodeError:
                data_source_info_dict = {}

            return data_source_info_dict
        return None

    @property
    def data_source_detail_dict(self):
        if self.data_source_type == 'upload_file':
            return {
                "upload_file": {
                    "id": self.id,
                    "name": self.name,
                    "size": self.file_size,
                    "extension": self.name.split(".")[-1].lower() if self.name.find(".") != -1 else "",
                    "mime_type": self.file_mime_type,
                    "created_by": self.created_by,
                    "created_at": int(self.created_at.timestamp()) if self.created_at else None,
                }
            }

        elif self.data_source_type in {"notion_import", "website_crawl"}:
            return json.loads(self.data_source_info)
        return {}

    @property
    def average_segment_length(self):
        if self.word_count and self.word_count != 0 and self.segment_count and self.segment_count != 0:
            return self.word_count // self.segment_count
        return 0

    @property
    def dataset_process_rule(self):
        rules = {
            "rules": {
                "pre_processing_rules": [
                    {
                        "id": "remove_extra_spaces",
                        "enabled": True
                    },
                    {
                        "id": "remove_urls_emails",
                        "enabled": False
                    }
                ],
                "segmentation": {
                    "separator": "\n\n",
                    "max_tokens": self.chunk_size,
                    "chunk_overlap": self.chunk_overlap,
                },
                "parent_mode": None,
                "subchunk_segmentation": None
            }
        }
        return DatasetProcessRule(
            id=1,
            dataset_id=self.dataset_id,
            mode="custom",
            rules=json.dumps(rules),
            created_by=self.created_by,
            created_at=self.created_at,
        )

    @property
    def dataset(self):
        return RagService.get_dataset(self.dataset_id, current_user)

    @property
    def segment_count(self):
        return self.chunk_num

    @property
    def hit_count(self):
        return 0

    @property
    def process_rule_dict(self):
        if self.dataset_process_rule_id:
            return self.dataset_process_rule.to_dict()
        return None

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "dataset_id": self.dataset_id,
            "position": self.position,
            "data_source_type": self.data_source_type,
            "data_source_info": self.data_source_info,
            "dataset_process_rule_id": self.dataset_process_rule_id,
            "batch": self.batch,
            "name": self.name,
            "created_from": self.created_from,
            "created_by": self.created_by,
            "created_api_request_id": self.created_api_request_id,
            "created_at": self.created_at,
            "processing_started_at": self.processing_started_at,
            "file_id": self.id,
            "word_count": self.word_count,
            "parsing_completed_at": self.parsing_completed_at,
            "cleaning_completed_at": self.cleaning_completed_at,
            "splitting_completed_at": self.splitting_completed_at,
            "tokens": self.tokens,
            "indexing_latency": self.indexing_latency,
            "completed_at": self.completed_at,
            "is_paused": self.is_paused,
            "paused_by": self.paused_by,
            "paused_at": self.paused_at,
            "error": self.error,
            "stopped_at": self.stopped_at,
            "indexing_status": self.indexing_status,
            "enabled": self.enabled,
            "disabled_at": self.disabled_at,
            "disabled_by": self.disabled_by,
            "archived": self.archived,
            "archived_reason": self.archived_reason,
            "archived_by": self.archived_by,
            "archived_at": self.archived_at,
            "updated_at": self.updated_at,
            "doc_type": self.doc_type,
            "doc_metadata": self.doc_metadata,
            "doc_form": self.doc_form,
            "doc_language": self.doc_language,
            "display_status": self.display_status,
            "data_source_info_dict": self.data_source_info_dict,
            "average_segment_length": self.average_segment_length,
            "dataset_process_rule": self.dataset_process_rule.to_dict() if self.dataset_process_rule else None,
            "dataset": self.dataset.to_dict() if self.dataset else None,
            "segment_count": self.segment_count,
            "hit_count": self.hit_count,
            "file_size": self.file_size,
            "file_suffix": self.file_suffix,
            "file_mime_type": self.file_mime_type,
            "chunk_num": self.chunk_num,
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "readonly": self.readonly,
        }

    @classmethod
    def from_dict(cls, data: dict):
        return cls(
            id=data.get("id"),
            tenant_id=data.get("tenant_id"),
            dataset_id=data.get("dataset_id"),
            position=data.get("position"),
            data_source_type=data.get("data_source_type"),
            data_source_info=json.dumps(data.get("data_source_info")),
            dataset_process_rule_id=data.get("dataset_process_rule_id"),
            batch=data.get("batch"),
            name=data.get("name"),
            created_from=data.get("created_from"),
            created_by=data.get("created_by"),
            created_api_request_id=data.get("created_api_request_id"),
            created_at=data.get("created_at"),
            processing_started_at=data.get("processing_started_at"),
            file_id=data.get("id"),
            word_count=data.get("word_count"),
            parsing_completed_at=data.get("parsing_completed_at"),
            cleaning_completed_at=data.get("cleaning_completed_at"),
            splitting_completed_at=data.get("splitting_completed_at"),
            tokens=data.get("tokens"),
            indexing_latency=data.get("indexing_latency"),
            completed_at=data.get("completed_at"),
            is_paused=data.get("is_paused"),
            paused_by=data.get("paused_by"),
            paused_at=data.get("paused_at"),
            error=data.get("error"),
            stopped_at=data.get("stopped_at"),
            indexing_status=data.get("indexing_status"),
            enabled=data.get("enabled"),
            disabled_at=data.get("disabled_at"),
            disabled_by=data.get("disabled_by"),
            archived=data.get("archived"),
            archived_reason=data.get("archived_reason"),
            archived_by=data.get("archived_by"),
            archived_at=data.get("archived_at"),
            updated_at=data.get("updated_at"),
            doc_type=data.get("doc_type"),
            doc_metadata=data.get("doc_metadata"),
            doc_form=data.get("doc_form"),
            doc_language=data.get("doc_language"),
            file_size=data.get("file_size"),
            file_suffix=data.get("file_suffix"),
            file_mime_type=data.get("file_mime_type"),
            chunk_num=data.get("chunk_num"),
            chunk_size=data.get("chunk_size"),
            chunk_overlap=data.get("chunk_overlap"),
            readonly=data.get("readonly"),
        )


class RagSegment(DocumentSegment):

    def __init__(self, *args, **kwargs):
        # 提取 DocumentSegment 特有的属性
        self.readonly = kwargs.pop('readonly', False)

        # 调用父类的初始化方法
        super().__init__(*args, **kwargs)

    @property
    def dataset(self):
        return RagService.get_dataset(self.dataset_id, current_user)

    @property
    def document(self):
        return RagService.get_document(self.dataset_id, self.document, current_user)

    @property
    def previous_segment(self):
        return None

    @property
    def next_segment(self):
        return None

    @property
    def child_chunks(self):
        return []

    def get_sign_content(self):
        text = self.content
        return text

    @classmethod
    def from_dict(cls, data: dict):
        return cls(
            id=data.get("id"),
            tenant_id=data.get("tenant_id"),
            dataset_id=data.get("dataset_id"),
            document_id=data.get("document_id"),
            position=data.get("position"),
            content=data.get("content"),
            answer=data.get("answer"),
            word_count=data.get("word_count"),
            tokens=data.get("tokens"),
            keywords=data.get("keywords"),
            index_node_id=data.get("index_node_id"),
            index_node_hash=data.get("index_node_hash"),
            hit_count=data.get("hit_count"),
            enabled=data.get("enabled"),
            disabled_at=data.get("disabled_at"),
            disabled_by=data.get("disabled_by"),
            status=data.get("status"),
            created_by=data.get("created_by"),
            created_at=data.get("created_at"),
            updated_by=data.get("updated_by"),
            updated_at=data.get("updated_at"),
            indexing_at=data.get("indexing_at"),
            completed_at=data.get("completed_at"),
            error=data.get("error"),
            stopped_at=data.get("stopped_at"),
            readonly=data.get("readonly"),
        )
