---
title: "[Python Alpha 挑战赛] 像RA一样自动化模版回测"
type: forum_insight
permalink: memory/forum_insights/forum_41165066237079_-python-alpha-ra
item_id: 41165066237079
votes: 0
tags: [forum, concentrated_weight]
---

# [Python Alpha 挑战赛] 像RA一样自动化模版回测

## Observations
- [summary] 最近在研究python alpha，发现除了换个写法，和RA其实没有区别，利用AI生成模版，字段进行相似度去重，可以比较快的进行脚本回测，然后给AI定向微调。

分享步骤：

1、python alpha模版构建

利用会议课程老师给的方法，让AI参考之前的思路转换生成模版，如下：

from brain.alphas import alpha
import numpy as np
import numpy.typing as npt

def ts_mean_mat(arr, win):
return np.nanmean(arr[-win:], axis=0)

def industry_neu(signal):
return signal

def post_process(signal, univ_mask):
sig = signal.copy()
valid = univ_mask.astype(bool) & np.isfinite(sig)
if np.any(valid):
absv = np.abs(sig[valid])
q = np.quantile(absv,0.98)
sig[np.abs(sig)>q] = np.nan
sig[valid] = sig[valid]/(np.nansum(np.abs(sig[valid]))+1e-8)
return sig

@alpha(data=[{datafield1},{datafield2}], store=[])
def alpha_openinterestweightedivotmcallitmput7s(data, store)->npt.NDArray[np.float32]:
t_x = ts_mean_mat(data.{datafield1}, 60)
t_fix = ts_mean_mat(data.{datafield2}, 60) + 1e-2
raw = t_x / t_fix
sig = industry_neu(raw)
sig = post_process(sig, data.universe[-1])
return sig.astype(np.float32)

2、导入自动回测框架脚本

`def gen_fixed_den_alpha(field_name:str): """ field_name：待遍历替换的分子字段名 return：完整可直接粘贴平台的python alpha代码 """ func_nm = field_name.replace("_","") code = BASE_TS_DEN_FIX_TPL.format(field_x=field_name, func_name=func_nm) return code`

`if __name__ == "__main__": # 待暴力遍历的全字段列表，自行补充所有备选字段 feilds = [] with open("USA_1_.txt", ) as f: for item in f.readlines(): if ",MATRIX" in item: feilds.append(item.split(",")[0]) print(len(feilds)) alpha_list = [] # 循环批量生成 for f in feilds: single_code = gen_fixed_den_alpha(f)<`
- [code_template] `ts_mean_mat(arr, win)`
- [code_template] `quantile(absv,0.98)`
- [code_template] `ts_mean_mat(data.{datafield1}, 60)`
- [code_template] `ts_mean_mat(data.{datafield2}, 60)`

## Relations
- informs [[MASTER_DECISION_TREE]]
- relates_to [[CONCENTRATED_WEIGHT]]
