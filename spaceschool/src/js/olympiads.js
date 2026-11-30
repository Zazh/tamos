/* Фильтры раздела «Олимпиады и конкурсы» (Р-10) — на клиенте, без запросов.
 *
 * Чипы «Все / Участвует Space School / Есть итоги» + выпадающие «Месяц» и «Уровень».
 * Строки и секции месяцев отрисованы сервером (templates/olympiads/list.html):
 *   <article data-olympiad data-month="12|year" data-level="city"
 *            data-participates="1|0" data-results="1|0" x-show="match($el)">
 * Секция месяца и метка «Прошедшие месяцы» прячутся, когда в них не осталось видимых
 * строк; счётчик месяца — подписи с сервера ({n: «n событий»}, json_script
 * #olympiad-count-labels). Без JS страница показывает весь список.
 */
export function registerOlympiads(Alpine) {
  Alpine.data("olympiadsFilter", () => ({
    kind: "all", // 'all' | 'school' | 'results'
    month: "", // '' | '1'…'12' | 'year'
    level: "", // '' | значение Olympiad.Level
    countLabels: {},

    init() {
      const labels = document.getElementById("olympiad-count-labels");
      this.countLabels = labels ? JSON.parse(labels.textContent) : {};
      // Ссылка с #o-<pk> (кнопка в новости): браузер прокрутил к якорю до Alpine, а Alpine
      // затем свернул длинные списки итогов выше — цель уезжает. Прокручиваем заново.
      const target = location.hash.startsWith("#o-") && document.getElementById(location.hash.slice(1));
      if (target) this.$nextTick(() => target.scrollIntoView({ block: "start" }));
    },

    match(el) {
      const d = el.dataset;
      if (this.kind === "school" && d.participates !== "1") return false;
      if (this.kind === "results" && d.results !== "1") return false;
      if (this.level && d.level !== this.level) return false;
      if (this.month && d.month !== this.month) return false;
      return true;
    },

    visibleIn(el) {
      let n = 0;
      for (const row of el.querySelectorAll("[data-olympiad]")) {
        if (this.match(row)) n += 1;
      }
      return n;
    },

    countLabel(section) {
      const n = this.visibleIn(section);
      return this.countLabels[n] ?? String(n);
    },

    reset() {
      this.kind = "all";
      this.month = "";
      this.level = "";
    },
  }));
}
