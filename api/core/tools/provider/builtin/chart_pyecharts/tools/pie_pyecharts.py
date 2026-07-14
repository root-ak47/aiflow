import io
import logging
from typing import Any, Union
from pyecharts.charts import Pie
from pyecharts import options as opts
from io import BytesIO

from core.tools.entities.tool_entities import ToolInvokeMessage
from core.tools.tool.builtin_tool import BuiltinTool

class PieChartPyechartsTool(BuiltinTool):
    def _validate_data_pair(self, data_str: str, labels_str: str) -> list:
        """验证数据对格式"""
        if not data_str:
            raise ValueError("数据不能为空")
        if not labels_str:
            raise ValueError("标签不能为空")
            
        data = data_str.split(";")
        labels = labels_str.split(";")
        
        if len(data) != len(labels):
            raise ValueError("数据与标签数量不一致")
        if len(data) < 2:
            raise ValueError("至少需要两组数据")

        try:
            return list(zip(labels, [float(d) if '.' in d else int(d) for d in data]))
        except ValueError as e:
            logging.error(f"数据转换失败: {str(e)}")
            raise ValueError("包含非数值数据") from e

    def _invoke(self, user_id: str, tool_parameters: dict[str, Any]) -> Union[ToolInvokeMessage, list[ToolInvokeMessage]]:
        try:
            # 必填参数校验
            if not tool_parameters.get("data"):
                return self.create_text_message("缺少数据参数")
            if not tool_parameters.get("labels"):
                return self.create_text_message("缺少标签参数")

            # 数据验证
            data_pair = self._validate_data_pair(
                tool_parameters["data"], 
                tool_parameters["labels"]
            )

            # 半径参数校验
            radius = ["30%", "75%"]
            if tool_parameters.get("radius"):
                try:
                    radius = [str(r) for r in tool_parameters["radius"].split(";")]
                    if len(radius) != 2 or not all(r.endswith('%') for r in radius):
                        raise ValueError
                except:
                    logging.warning("radius参数格式错误，使用默认值")
                    radius = ["30%", "75%"]

            # values and labels
            values = tool_parameters.get("data", "")
            values = values.split(";")

            labels = tool_parameters.get("labels", "")
            if not labels:
                labels = []
                for i in range(1, len(data)+1):
                    labels.append(str(i))
            else:
                labels = labels.split(";")

            # 标题参数处理
            plot_title = tool_parameters.get("title", "饼图分析").strip()[:50]  # 限制标题长度

            # 创建饼图对象
            pie = Pie()
            pie.add(
                series_name="占比",
                data_pair=list(zip(labels, values)),
                radius=["30%", "75%"],
                center=["50%", "50%"],
                label_opts=opts.LabelOpts(is_show=True, formatter="{b}: {d}%")
            )
            pie.set_global_opts(
                title_opts=opts.TitleOpts(title=plot_title, pos_left="center"),
                legend_opts=opts.LegendOpts(orient="vertical", pos_top="15%", pos_left="2%")
            )

            # 生成HTML内容
            html_content = pie.render_embed()
            buffer = BytesIO(html_content.encode("utf-8"))
            
            return [
                self.create_text_message("饼图生成成功"),
                self.create_blob_message(blob=buffer.read(), meta={"mime_type": "text/html"})
            ]

        except ValueError as ve:
            logging.error(f"参数验证错误: {str(ve)}")
            return self.create_text_message(f"参数错误: {str(ve)}")
        except Exception as e:
            logging.error(f"图表生成失败: {str(e)}")
            return self.create_text_message(f"系统错误: {str(e)}")