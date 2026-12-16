---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-015"
title: "利用者（ENT-001）とDjango認証基盤の利用者モデルの対応付け"
design_type: "権限・認証"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "AbstractBaseUserを継承した独自の利用者モデルを最初からAUTH_USER_MODELとし、正規化メールアドレスをUSERNAME_FIELD、利用者区分を独自項目、パスワードをDjango標準のソルト付きハッシュで保持する"
---

# ADDR：利用者（ENT-001）とDjango認証基盤の利用者モデルの対応付け

## 1. 決定内容

ENT-001は `AbstractBaseUser` を継承した `accounts.User` として実装して最初のマイグレーションから `AUTH_USER_MODEL` に設定し、正規化後のメールアドレス（一意）を `USERNAME_FIELD`、氏名・利用者区分（`buyer`／`admin`）・登録日時を独自項目、パスワードを `set_password` によるDjango標準のハッシュ（既定のPBKDF2、ソルト付き）で保持する。`PermissionsMixin`・`is_staff`・`is_superuser`・`last_login` は持たない。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-001、FR-002、FR-004、FR-060、NFR-SC-01、NFR-SC-12、NFR-SC-15、NFR-EN-09 | メールアドレスでのログイン、2区分の利用者区分、復元できない形式での保存、管理者の付与手段の限定、Django 5.2 |
| 受入条件 | AC-UC-001-003、AC-UC-001-004、AC-UC-001-014、AC-UC-002-004、AC-UC-002-005、AC-UC-013-002（docs/requirements/use-cases/） | 正規化・重複、区分を指定できない登録、照合、失敗の区別なし、投入した利用者のログイン |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）3章・6.2 | Django 5.2 LTS、追加の認証基盤を指定しない |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | LDB-001 docs/architecture/db-logical-design.md（版1.1）ENT-001、7.1（ATTR-ENT-001-001〜ATTR-ENT-001-006）、17章 PHY-HO-002、18章 OQ-LDB-004 | 属性とDjangoの利用者モデルの項目の対応。OQ-LDB-004の解決 |
| 関連ADDR | ADDR-001、ADDR-002、ADDR-007、ADDR-009、ADDR-012 | 認証・セッション（ADDR-001・ADDR-002）、accountsへの配置（ADDR-007）、区分の値（ADDR-009）、利用者IDの採番（ADDR-012） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-004、TASK-005、TASK-006、TASK-016 | モデル・マイグレーション、ログイン、会員登録、初期データ一括投入に適用 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-015 | 委譲された未決事項CK-15 |

## 3. 決定理由

要件はメールアドレスでのログイン・2区分のロール・一方向変換を求めるが、Django標準の `User` はユーザー名が必須で管理サイト用の権限項目を持ちENT-001と一致せず、別表のプロフィールで補う案は利用者を2つの表に分けて一意性と初期化時の削除を二重に管理することになる。独自の利用者モデルはプロジェクト開始時にしか安全に設定できず後からの差替えはマイグレーションの作り直しを要するため、TASK-004の最初のマイグレーションで固定する。

## 4. 後続AIが守る制約（該当時のみ）

- 継承項目の `last_login` は `last_login = None` で除き、ENT-001にない項目を追加しない。`is_active` は常に真の既定を使い、利用者の無効化機能を作らない。
- メールアドレスの正規化（前後の空白除去と全体の英小文字化）はaccountsのservicesの1関数で行い、会員登録・ログイン・初期データ一括投入で共通に使う。ドメイン部だけを小文字化する `BaseUserManager.normalize_email` を正規化に使わない。
- 会員登録の利用者区分は常に `buyer` とし、要求に含まれる区分の値を無視する（NFR-SC-15）。`createsuperuser` 等で管理者を作る手段を使わない・案内しない。
- 照合はDjangoの `ModelBackend` 相当（`USERNAME_FIELD` で検索し `check_password` で照合）を使い、利用者が存在しない場合とパスワード不一致を応答で区別しない（CMN-05）。パスワードハッシャーはDjangoの既定を変更しない。
- パスワードの平文はハッシュ化と照合の処理以外で保持・ログ出力・応答しない。
