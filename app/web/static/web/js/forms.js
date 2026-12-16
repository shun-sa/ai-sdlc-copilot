// trace: ADDR-014
// 画面の二重送信防止（ADDR-014）。外部CDN・ビルド工程・SPAフレームワークを使わない同梱スクリプト。
// - data-confirm を持つフォームは送信前に確認を求め（MSG-01）、承諾しない場合は送信も無効化もしない。
// - data-once を持つフォームは送信後に送信ボタンを無効化し、応答画面が表示されるまで再送させない。
//   無効化は送信を妨げないよう submit イベントの後（setTimeout）に行う。
// - ブラウザの戻る操作で表示された画面（bfcache）では pageshow で操作可能に戻す。
(function () {
  "use strict";

  function setDisabled(form, disabled) {
    var buttons = form.querySelectorAll("button[type=submit], input[type=submit]");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].disabled = disabled;
      if (disabled) {
        buttons[i].setAttribute("aria-busy", "true");
      } else {
        buttons[i].removeAttribute("aria-busy");
      }
    }
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement)) {
      return;
    }
    var message = form.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
      event.preventDefault();
      return;
    }
    if (!form.hasAttribute("data-once")) {
      return;
    }
    if (form.getAttribute("data-submitting") === "true") {
      event.preventDefault();
      return;
    }
    form.setAttribute("data-submitting", "true");
    window.setTimeout(function () {
      setDisabled(form, true);
    }, 0);
  });

  window.addEventListener("pageshow", function () {
    var forms = document.querySelectorAll("form[data-once]");
    for (var i = 0; i < forms.length; i++) {
      forms[i].removeAttribute("data-submitting");
      setDisabled(forms[i], false);
    }
  });
})();
