import io
from typing import Any, Union
import logging
from pyecharts.charts import Bar
from pyecharts import options as opts
from io import BytesIO

from core.tools.entities.tool_entities import ToolInvokeMessage
from core.tools.tool.builtin_tool import BuiltinTool

class BarChartPyechartsTool(BuiltinTool):
    def _validate_numeric_list(self, data_str: str, param_name: str) -> list:
        """验证并转换数字列表"""
        if not data_str:
            raise ValueError(f"{param_name} cannot be empty")
            
        elements = data_str.split(";")
        if len(elements) == 0:
            raise ValueError(f"{param_name} contains no valid data")
            
        try:
            return [float(i) if '.' in i else int(i) for i in elements]
        except ValueError as e:
            logging.error(f"Invalid data format in {param_name}: {str(e)}")
            raise ValueError(f"{param_name} contains non-numeric values") from e

    def _invoke(self, user_id: str, tool_parameters: dict[str, Any]) -> Union[ToolInvokeMessage, list[ToolInvokeMessage]]:
        try:
            # 校验必填参数
            if not tool_parameters.get("data1"):
                return self.create_text_message("data1 is required")

            # 处理数据1
            data1 = self._validate_numeric_list(tool_parameters["data1"], "data1")
            
            # 处理数据2（可选）
            data2 = []
            if tool_parameters.get("data2"):
                data2 = self._validate_numeric_list(tool_parameters["data2"], "data2")
                if len(data2) != len(data1):
                    return self.create_text_message("data1 and data2 must have same length")

            # 处理x轴标签
            x_attr = tool_parameters.get("x_attr", "").split(";") if tool_parameters.get("x_attr") else []
            if x_attr:
                if len(x_attr) != len(data1):
                    return self.create_text_message("x_attr length must match data1 length")
            else:
                x_attr = [str(i+1) for i in range(len(data1))]  # 生成默认序号

            # 校验标签参数
            tag1 = tool_parameters.get("tag1", "Series1").strip()
            tag2 = tool_parameters.get("tag2", "Series2").strip() if tool_parameters.get("data2") else None
            if not tag1:
                return self.create_text_message("tag1 cannot be empty")
            if tag2 and not tag2:
                return self.create_text_message("tag2 cannot be empty when data2 exists")

            # 标题校验
            plot_title = tool_parameters.get("title", "Bar Chart").strip()[:50]
            plot_subtitle = tool_parameters.get("subtitle", "").strip()[:50]

            # 创建图表
            bar = Bar()
            bar.add_xaxis(x_attr)
            bar.add_yaxis(tag1, data1)
            if data2:
                bar.add_yaxis(tag2, data2)
                
            bar.set_global_opts(title_opts=opts.TitleOpts(title=plot_title, subtitle=plot_subtitle))

            # 生成HTML内容
            html_content = bar.render_embed()
            buffer = BytesIO(html_content.encode("utf-8"))
            
            return [
                self.create_text_message("Bar chart generated successfully"),
                self.create_blob_message(blob=buffer.read(), meta={"mime_type": "text/html"})
            ]

        except ValueError as ve:
            logging.error(f"Parameter validation error: {str(ve)}")
            return self.create_text_message(f"Parameter error: {str(ve)}")
        except Exception as e:
            logging.error(f"Chart generation failed: {str(e)}")
            return self.create_text_message(f"Internal error: {str(e)}")