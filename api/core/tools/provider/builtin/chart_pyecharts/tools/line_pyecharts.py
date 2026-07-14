import io
import logging
from typing import Any, Union
from pyecharts.charts import Line
from pyecharts import options as opts
from io import BytesIO

from core.tools.entities.tool_entities import ToolInvokeMessage
from core.tools.tool.builtin_tool import BuiltinTool

class LineChartPyechartsTool(BuiltinTool):
    def _validate_numeric_list(self, data_str: str, param_name: str) -> list:
        """验证并转换数字列表（兼容整数和浮点数）"""
        if not data_str:
            raise ValueError(f"{param_name}不能为空")
            
        elements = data_str.split(";")
        if len(elements) < 2:
            raise ValueError(f"{param_name}至少需要2个数据点")
            
        try:
            return [float(i) if '.' in i else int(i) for i in elements]
        except ValueError as e:
            logging.error(f"数值转换失败 {param_name}: {str(e)}")
            raise ValueError(f"{param_name}包含非数字值") from e

    def _invoke(self, user_id: str, tool_parameters: dict[str, Any]) -> Union[ToolInvokeMessage, list[ToolInvokeMessage]]:
        try:
            # 参数校验
            if not tool_parameters.get("data1"):
                return self.create_text_message("data1是必填参数")

            # 处理数据1
            data1 = self._validate_numeric_list(tool_parameters["data1"], "data1")
            
            # 处理数据2（可选）
            data2 = []
            if tool_parameters.get("data2"):
                data2 = self._validate_numeric_list(tool_parameters["data2"], "data2")
                if len(data2) != len(data1):
                    return self.create_text_message("data1和data2长度必须一致")

            # 处理x轴标签
            x_attr = tool_parameters.get("x_attr", "").split(";") if tool_parameters.get("x_attr") else []
            if x_attr:
                if len(x_attr) != len(data1):
                    return self.create_text_message("x_attr长度需与data1一致")
            else:
                x_attr = [str(i+1) for i in range(len(data1))]  # 生成默认序号

            # 标签校验
            tag1 = tool_parameters.get("tag1", "系列1").strip()
            tag2 = tool_parameters.get("tag2", "系列2").strip() if data2 else None
            if not tag1:
                return self.create_text_message("tag1不能为空")
            if tag2 and not tag2:
                return self.create_text_message("存在data2时必须提供tag2")
            
            # 标题校验
            plot_title = tool_parameters.get("title", "Line Chart").strip()[:50]
            plot_subtitle = tool_parameters.get("subtitle", "Line Chart Subtitle").strip()[:50]
            
            # 创建折线图对象
            line = Line()
            line.add_xaxis(x_attr)
            line.add_yaxis(
                tag1,
                data1,
                is_smooth=True,  # 平滑曲线
                symbol="diamond",  # 数据点形状
                linestyle_opts=opts.LineStyleOpts(width=3, type_="solid")  # 虚线样式
            )
            if data2:
                line.add_yaxis(
                    tag2,
                    data2,
                    is_smooth=True,  # 平滑曲线
                    symbol="diamond",  # 数据点形状
                    linestyle_opts=opts.LineStyleOpts(width=3, type_="solid")  # 虚线样式
                )
            line.set_global_opts(
                title_opts=opts.TitleOpts(title=plot_title, subtitle=plot_subtitle),
                tooltip_opts=opts.TooltipOpts(trigger="axis"),  # 提示框触发方式
                # visualmap_opts=opts.VisualMapOpts(max_=300)  # 可视化映射组件
            )

            # 生成HTML内容
            html_content = line.render_embed()
            buffer = BytesIO(html_content.encode("utf-8"))
            
            return [
                self.create_text_message("折线图生成成功"),
                self.create_blob_message(blob=buffer.read(), meta={"mime_type": "text/html"})
            ]

        except ValueError as ve:
            logging.error(f"参数验证错误: {str(ve)}")
            return self.create_text_message(f"参数错误: {str(ve)}")
        except Exception as e:
            logging.error(f"图表生成失败: {str(e)}")
            return self.create_text_message(f"系统错误: {str(e)}")