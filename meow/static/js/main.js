// ═══════════════════════════════════════════════════════════
//  ТЕМА (🌙 / ☀️)
// ═══════════════════════════════════════════════════════════
(function () {
    if (localStorage.getItem("theme") === "dark") document.body.classList.add("dark");
    updateThemeIcons();
    var savedPalette = localStorage.getItem("palette") || "classic";
    document.body.classList.add("palette-" + savedPalette);
    var btn = document.querySelector('.palette-btn[data-palette="' + savedPalette + '"]');
    if (btn) btn.classList.add("active");
})();

function updateThemeIcons() {
    var dark = document.body.classList.contains("dark");
    var moon = document.getElementById("iconMoon");
    var sun = document.getElementById("iconSun");
    if (moon) moon.style.display = dark ? "none" : "";
    if (sun) sun.style.display = dark ? "" : "none";
}

function toggleTheme() {
    document.body.classList.toggle("dark");
    localStorage.setItem("theme", document.body.classList.contains("dark") ? "dark" : "light");
    updateThemeIcons();
}

// ═══════════════════════════════════════════════════════════
//  ПАЛИТРА (⭐ → дропдаун)
// ═══════════════════════════════════════════════════════════
var PALETTES = ["classic", "cool", "pink", "green", "purple", "mono"];

function applyPalette(name) {
    PALETTES.forEach(function (p) { document.body.classList.remove("palette-" + p); });
    document.body.classList.add("palette-" + name);
    localStorage.setItem("palette", name);
    document.querySelectorAll(".palette-btn").forEach(function (b) { b.classList.remove("active"); });
    var btn = document.querySelector('.palette-btn[data-palette="' + name + '"]');
    if (btn) btn.classList.add("active");
}

// ⭐ — переключает палитру по кругу (classic → cool → pink → green → purple → mono → classic...)
function cyclePalette() {
    var cur = localStorage.getItem("palette") || "classic";
    var next = PALETTES[(PALETTES.indexOf(cur) + 1) % PALETTES.length];
    applyPalette(next);
}

// ═══════════════════════════════════════════════════════════
//  ВКЛАДКИ
// ═══════════════════════════════════════════════════════════
function switchTab(tab) {
    document.getElementById("loginForm").style.display = tab === "login" ? "block" : "none";
    document.getElementById("registerForm").style.display = tab === "register" ? "block" : "none";
    document.querySelectorAll(".tabs button").forEach(function (b) { b.classList.remove("active"); });
    document.getElementById("tab-" + tab).classList.add("active");
}

// ═══════════════════════════════════════════════════════════
//  ЗВЁЗДЫ РЕЙТИНГА (SVG)
// ═══════════════════════════════════════════════════════════
function initStars() {
    var box = document.getElementById("rateStars");
    var input = document.getElementById("rateInput");
    if (!box || !input) return;
    var spans = box.querySelectorAll("span");
    var current = parseInt(input.value || "0", 10);

    function render(hover) {
        var target = (hover !== undefined && hover >= 0) ? hover + 1 : current;
        spans.forEach(function (s, i) {
            var svg = s.querySelector("svg");
            if (!svg) return;
            if (i < target) { svg.classList.add("on"); svg.classList.remove("off"); }
            else { svg.classList.add("off"); svg.classList.remove("on"); }
        });
    }

    spans.forEach(function (s, i) {
        s.addEventListener("mouseenter", function () { render(i); });
        s.addEventListener("mouseleave", function () { render(-1); });
        s.addEventListener("click", function () { current = i + 1; input.value = current; render(-1); });
    });
    render(-1);
}

// ═══════════════════════════════════════════════════════════
//  КОТ-ПАРОЛЬ
// ═══════════════════════════════════════════════════════════
var CAT_SYMBOLS = ['𓃬', '𓃭', 'ฅ'];

function maskValue(real) {
    var arr = Array.from(real);
    var s = '';
    for (var i = 0; i < arr.length; i++) s += CAT_SYMBOLS[i % CAT_SYMBOLS.length];
    return s;
}

function initCatPassword(displayId, hiddenId) {
    var display = document.getElementById(displayId);
    var hidden = document.getElementById(hiddenId);
    if (!display || !hidden) return;
    var real = '';
    display.dataset.visible = 'false';
    if (hidden.value) { real = hidden.value; display.value = maskValue(real); }

    display.addEventListener('input', function () {
        if (display.dataset.visible === 'true') {
            real = display.value; hidden.value = real; onPwChange(displayId, real); return;
        }
        var disp = Array.from(display.value);
        var realArr = Array.from(real);
        var catSet = {};
        CAT_SYMBOLS.forEach(function (c) { catSet[c] = true; });
        var newReal = []; var ri = 0; var hasNew = false;
        for (var i = 0; i < disp.length; i++) {
            if (!catSet[disp[i]]) { newReal.push(disp[i]); hasNew = true; }
            else if (ri < realArr.length) { newReal.push(realArr[ri]); ri++; }
        }
        if (hasNew || disp.length !== realArr.length) {
            real = newReal.join(''); hidden.value = real;
            display.value = maskValue(real);
            display.setSelectionRange(display.value.length, display.value.length);
        }
        onPwChange(displayId, real);
    });
}

function onPwChange(displayId, value) {
    if (displayId === 'reg_pw_display') { updateStrengthMeter(value); checkPasswordMatch(); }
    if (displayId === 'reg_pw2_display') checkPasswordMatch();
}

function togglePwVisibility(displayId, hiddenId, btn) {
    var display = document.getElementById(displayId);
    var hidden = document.getElementById(hiddenId);
    if (!display || !hidden) return;
    if (display.dataset.visible === 'true') {
        display.dataset.visible = 'false';
        btn.textContent = '👁 мямямя';
        display.value = maskValue(hidden.value);
    } else {
        display.dataset.visible = 'true';
        btn.textContent = '👁 мямямя';
        display.value = hidden.value;
    }
}

// ═══════════════════════════════════════════════════════════
//  НАДЁЖНОСТЬ ПАРОЛЯ
// ═══════════════════════════════════════════════════════════
function hasSequence(pw) {
    var seq = 'abcdefghijklmnopqrstuvwxyz0123456789';
    var rev = 'zyxwvutsrqponmlkjihgfedcba9876543210';
    var lower = pw.toLowerCase();
    for (var i = 0; i < lower.length - 2; i++) {
        var t = lower.substring(i, i + 3);
        if (seq.indexOf(t) !== -1 || rev.indexOf(t) !== -1) return true;
        if (lower[i] === lower[i+1] && lower[i+1] === lower[i+2]) return true;
    }
    return false;
}

function updateStrengthMeter(pw) {
    var box = document.getElementById('pwStrength');
    var fill = document.getElementById('pwStrengthFill');
    var label = document.getElementById('pwStrengthLabel');
    var checksList = document.getElementById('pwChecks');
    if (!box || !fill || !label) return;
    if (!pw) { box.hidden = true; return; }
    box.hidden = false;

    var checks = {
        len12: pw.length >= 12,
        lower: /[a-z]/.test(pw),
        upper: /[A-Z]/.test(pw),
        digit: /[0-9]/.test(pw),
        special: /[^a-zA-Z0-9]/.test(pw),
        nospaces: pw.length > 0 && !/\s/.test(pw),
        noseq: !hasSequence(pw)
    };

    var score = 0;
    for (var k in checks) if (checks[k]) score++;

    // ЖЁСТКО: короткий пароль = котик разочарован, несмотря на остальные проверки
    if (pw.length < 5) {
        score = 0;  // «Котик презрительно отворачивается»
    } else if (pw.length < 8) {
        score = 1;  // «Слабее мурчания спящего кота»
    }

    fill.style.width = (score / 7 * 100) + '%';

    var labels = [
        'Котик презрительно отворачивается',
        'Слабее мурчания спящего кота',
        'Так себе, котик зевает',
        'Средне, котик задумался',
        'Неплохо, котик навострил уши',
        'Хорошо, котик доволен',
        'Отлично, котик впечатлён',
        'Безупречно! Котик в восторге'
    ];
    label.textContent = labels[score];

    var colors = ['#e57373','#e57373','#ff9800','#ff9800','#ffd54f','#aed581','#81c784','#4caf50'];
    fill.style.background = colors[score];

    if (checksList) {
        checksList.querySelectorAll('li').forEach(function (li) {
            li.classList.toggle('ok', !!checks[li.dataset.check]);
        });
    }
}

// ═══════════════════════════════════════════════════════════
//  СОВПАДЕНИЕ ПАРОЛЕЙ
// ═══════════════════════════════════════════════════════════
function checkPasswordMatch() {
    var pw1 = document.getElementById('reg_pw_real');
    var pw2 = document.getElementById('reg_pw2_real');
    var el = document.getElementById('pwMatch');
    if (!pw1 || !pw2 || !el) return;
    if (!pw2.value) { el.hidden = true; return; }
    el.hidden = false;
    if (pw1.value === pw2.value) { el.textContent = '✓ Пароли совпадают'; el.className = 'pw-match ok'; }
    else { el.textContent = '✗ Пароли не совпадают'; el.className = 'pw-match fail'; }
}

// ═══════════════════════════════════════════════════════════
//  INIT
// ═══════════════════════════════════════════════════════════
document.addEventListener("DOMContentLoaded", function () {
    initStars();
    initCatPassword('login_pw_display', 'login_pw_real');
    initCatPassword('reg_pw_display', 'reg_pw_real');
    initCatPassword('reg_pw2_display', 'reg_pw2_real');
    initCatPassword('prof_pw_display', 'prof_pw_real');

    var regForm = document.getElementById('registerForm');
    if (regForm) {
        regForm.addEventListener('submit', function (e) {
            var pw1 = document.getElementById('reg_pw_real');
            var pw2 = document.getElementById('reg_pw2_real');
            if (pw1 && pw2 && pw1.value !== pw2.value) {
                e.preventDefault();
                alert('Пароли не совпадают! Котик недоволен.');
            }
        });
    }
});

    initStars();
    initCatPassword('login_pw_display', 'login_pw_real');
    initCatPassword('reg_pw_display', 'reg_pw_real');
    initCatPassword('reg_pw2_display', 'reg_pw2_real');
    initCatPassword('prof_pw_display', 'prof_pw_real');

    var regForm = document.getElementById('registerForm');
    if (regForm) {
        regForm.addEventListener('submit', function (e) {
            var pw1 = document.getElementById('reg_pw_real');
            var pw2 = document.getElementById('reg_pw2_real');
            if (pw1 && pw2 && pw1.value !== pw2.value) {
                e.preventDefault();
                alert('Пароли не совпадают! Котик недоволен.');
            }
        });
    }