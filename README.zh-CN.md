<p align="center">
  <a href="https://genmount.com/zh/gateway">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./.github/readme/logo-dark.png" />
      <img src="./.github/readme/logo-light.png" width="120" height="120" alt="Genmount logo" />
    </picture>
  </a>
</p>

<h1 align="center">Genmount Gateway 治理网关</h1>

<p align="center"><strong>你用你的大模型，治理这一层用我们的。</strong></p>

<p align="center">
  <a href="./README.md">English</a> ·
  <strong>中文</strong> ·
  <a href="https://genmount.com/zh/gateway">官网</a> ·
  <a href="https://doi.org/10.5281/zenodo.25450967">论文</a> ·
  <a href="mailto:service@doorm.ai">联系我们</a>
</p>

<p align="center">
  <a href="https://doi.org/10.5281/zenodo.25450967"><img src="https://img.shields.io/badge/DOI-10.5281%2Fzenodo.25450967-1682d4" alt="DOI" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF-Apache%202.0-blue" alt="许可：Apache 2.0" /></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&amp;logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/%E4%BE%9D%E8%B5%96-%E6%97%A0-758d7b" alt="无依赖" />
  <img src="https://img.shields.io/badge/%E7%8A%B6%E6%80%81-%E6%97%A9%E6%9C%9F%E9%A2%84%E8%A7%88-orange" alt="状态：早期预览" />
</p>

医疗、金融、法律用大模型，每家都要重写同样的东西：遮住个人信息，拦住不该说的，留下记录，事后能查。这个工具专做这一部分，套在任何模型外面。

```python
import os
from genmount_gateway import Gateway

gateway = Gateway(key=bytes.fromhex(os.environ["GATEWAY_KEY"]), log="log.jsonl")

@gateway.wrap
def ask(question: str) -> str:
    return call_your_model(question)      # 任何模型，任何厂商

print(ask("几点开门？").text)              # 只显示这个文字
```

先生成一把密钥：`python -c "import secrets; print(secrets.token_hex(32))"`，像密码一样保管。

## 三个部分

**双院制。** 模型只管写，规则管能不能发。问题先过规则再给模型，回答先过规则再给用户。模型推翻不了规则；任何一步出错，都不放行。

**只留指纹，不留原文。** 常见格式的邮箱、电话、银行卡号、证件号，以及看起来像 API 密钥或私钥的字符串，在交给模型之前就遮住。日志里只有带密钥的指纹，没有原文。

**可以核对的记录。** 每次回答、每次拒答都是哈希链里的一行，改动或删掉一行都能查出来。提供当时的问题和模型的回答，就可以回放一条记录，看同一套规则现在还会不会作出同样的决定。出错的记录无法回放。

```bash
python -m genmount_gateway verify log.jsonl --expect-head <另存的最新哈希>
```

不带 `--expect-head` 时，查不出末尾被截掉，也查不出整份日志被重做。

## 试一下

```bash
git clone https://github.com/doorm-ai/Genmount-Gateway
python Genmount-Gateway/examples/quickstart.py
```

## 换成你自己的规则

规则包是一个 JSON 文件，每条规则有 `id`、适用阶段 `stages`（`question` 提问、`answer` 回答）、`pattern` 和 `message`。[`starter.json`](src/genmount_gateway/packs/starter.json) 里有三条示例，不够实际使用。

```python
from genmount_gateway import Gateway, RulePack
gateway = Gateway(key, "log.jsonl", RulePack.load("my-rules.json"))
```

## 它不做什么

- 不保证回答正确，也不保证系统安全。规则是文字匹配，会有遗漏，比如姓名、拐弯抹角的提问，以及用其他字母表里的形似字母冒充。也会扣下一些只是提到禁用说法的好回答，比如在提醒别这么写的时候。
- 不核对出处。[论文](https://doi.org/10.5281/zenodo.25450967)讲的是全部 11 道门，这个工具只包含其中一部分。
- 硬盘上不留原文，但 Python 无法保证内存被彻底清除。你用的模型厂商怎么留存数据，以他们的规定为准。
- 只要是收文字、出文字的函数都能套。针对具体模型的测试结果还没有发布。
- 不是医疗器械，不是法律意见，也不是任何法规的认证。
- 约有一成与银行卡无关的 13 到 19 位数字（如订单号、毫秒时间戳）会通过卡号检查，被当成银行卡遮住。

## 这个仓库里没有的

行业规则包、云端服务和企业部署需另签协议：service@doorm.ai。

## 许可

[Apache 2.0](LICENSE)。不含 Genmount 名称和 logo 的授权，见 [NOTICE](NOTICE)。版权所有 2026 DOORM AI PTE. LTD.
