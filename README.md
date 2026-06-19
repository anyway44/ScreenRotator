# Screen Rotator (画面回転ユーティリティ)

X11環境のLinuxタブレット（antiX, MX Linux, Q4OS, CachyOSなど）で、画面の表示方向（`xrandr`）とタッチスクリーンの入力座標（`xinput`の座標変換行列）を連動して回転させるための軽量Pythonユーティリティです。

## 特徴
1. **連動回転**: 画面を回転させた際に、タッチパネルのタッチ位置がずれないように追従させます。
2. **GUI・CLI両対応**: タッチで操作できるシンプルな画面と、物理ボタンやショートカットキーに割り当てて画面をトグル回転できるコマンドラインインターフェースを搭載しています。
3. **デバイス自動検出 & 手動設定**: 主要なタッチスクリーンデバイス（Wacom, Goodix, Elan等）を自動検出し、Settingsからカスタム選択も可能です。設定は `~/.config/screen-rotator/config.json` に保存されます。
4. **自動画面回転 (センサー連動)**: 内蔵の加速度センサー（accel_3d）を検知し、本体を物理的に傾けるだけで画面とタッチ入力を自動回転させます。

---

## 必要条件・インストール

他のPCへ持っていく際は、フォルダ（`ScreenRotator`）ごとコピーしてください。

フォルダ内にある `install.sh` を実行することで、必要な環境（Tkinter、xrandr、xinput等）のインストールと実行権限の付与を自動で行います。

```bash
# 1. フォルダ内に移動
cd "/path/to/ScreenRotator"

# 2. インストールスクリプトの実行 (パスワード入力を求められます)
chmod +x install.sh
./install.sh
```

このスクリプトは、Debian/Ubuntu系（antiX、MX Linux、Q4OSなど）とArch Linux系（CachyOSなど）の両方に対応しています。その他のディストリビューションの場合は、`install.sh` 内のログを参考に手動でパッケージをインストールしてください。

---

## 使い方

### GUIの起動
ファイルをダブルクリックするか、ターミナルから以下を実行します。
```bash
./screen_rotator.py
```
* **画面中央の「▲」**: 現在の画面向きを示しています。
* **ボタン (Normal / Right / Inverted / Left)**: タップすると画面とタッチ座標がその方向に回転します。
* **Auto Rotate (自動回転)**: チェックを入れると、加速度センサーを使って本体の傾きに画面が自動追従するようになります。
* **⚙ Settings (設定)**: タップすると詳細設定が開き、対象のディスプレイ（eDP-1 等）や、回転させたいタッチスクリーンデバイスを選択できます（複数選択可能）。

### CLI（コマンドライン）での使用
物理ボタンやデスクトップのショートカットキー、キーボードショートカットに登録して使う場合に便利です。

* **自動回転モードの開始 (バックグラウンド監視)**
  ```bash
  ./screen_rotator.py --auto
  ```
* **順次回転 (時計回りに90度ずつ回転)**
  ```bash
  ./screen_rotator.py --rotate next
  ```
* **特定の方向に直接回転**
  ```bash
  ./screen_rotator.py --rotate normal
  ./screen_rotator.py --rotate right
  ./screen_rotator.py --rotate inverted
  ./screen_rotator.py --rotate left
  ```
* **接続されているディスプレイとポインティングデバイスを一覧表示**
  ```bash
  ./screen_rotator.py --list
  ```

---

## 物理ボタン・キーボードへの割り当て方法

1. ディストリビューションのシステム設定（例：MX Linuxなら「キーボードショートカット」、antiXなら「コントロールセンター」のキー設定）を開きます。
2. 新規のショートカットを作成します。
3. コマンドに本スクリプトのフルパスを指定し、`--rotate next` オプションを付けます。
   * 例: `/home/uehara/Linux Dev/ScreenRotator/screen_rotator.py --rotate next`
4. タブレット側面の物理ボタン（ボリュームボタンや回転ロックボタンなど）またはキーボードの任意のキーを割り当てます。
