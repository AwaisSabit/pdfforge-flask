// PDFForge browser helpers: dark mode, drag-and-drop, file reordering.
(function () {
  "use strict";

  // ----- dark mode toggle -----
  var toggle = document.getElementById("theme-toggle");
  function syncToggleLabel() {
    var dark = document.documentElement.getAttribute("data-theme") === "dark";
    toggle.textContent = dark ? "Light mode" : "Dark mode";
  }
  if (toggle) {
    syncToggleLabel();
    toggle.addEventListener("click", function () {
      var current = document.documentElement.getAttribute("data-theme");
      var next = current === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      try { localStorage.setItem("pdfforge-theme", next); } catch (e) {}
      syncToggleLabel();
    });
  }

  // ----- home page tool search -----
  var search = document.getElementById("tool-search");
  if (search) {
    search.addEventListener("input", function () {
      var query = search.value.trim().toLowerCase();
      document.querySelectorAll(".tool-group").forEach(function (group) {
        var visible = 0;
        group.querySelectorAll(".tool-card").forEach(function (card) {
          var match = !query ||
            card.textContent.toLowerCase().indexOf(query) !== -1;
          card.style.display = match ? "" : "none";
          if (match) visible += 1;
        });
        group.style.display = visible ? "" : "none";
      });
    });
  }

  // ----- drag and drop + file list -----
  document.querySelectorAll("[data-dropzone]").forEach(function (zone) {
    var input = zone.querySelector('input[type="file"]');
    var list = zone.querySelector("[data-file-list]");
    if (!input) return;
    var reorderable = input.hasAttribute("data-reorder");

    function renderList() {
      if (!list) return;
      list.innerHTML = "";
      Array.prototype.forEach.call(input.files, function (file, index) {
        var item = document.createElement("li");
        var name = document.createElement("span");
        name.textContent = (index + 1) + ". " + file.name;
        item.appendChild(name);
        if (reorderable && input.files.length > 1) {
          var buttons = document.createElement("span");
          buttons.className = "move-buttons";
          var up = document.createElement("button");
          up.type = "button";
          up.textContent = "Up";
          up.disabled = index === 0;
          up.addEventListener("click", function () { move(index, index - 1); });
          var down = document.createElement("button");
          down.type = "button";
          down.textContent = "Down";
          down.disabled = index === input.files.length - 1;
          down.addEventListener("click", function () { move(index, index + 1); });
          buttons.appendChild(up);
          buttons.appendChild(down);
          item.appendChild(buttons);
        }
        list.appendChild(item);
      });
    }

    function move(from, to) {
      var files = Array.prototype.slice.call(input.files);
      var moved = files.splice(from, 1)[0];
      files.splice(to, 0, moved);
      var transfer = new DataTransfer();
      files.forEach(function (file) { transfer.items.add(file); });
      input.files = transfer.files;
      renderList();
    }

    input.addEventListener("change", renderList);

    ["dragenter", "dragover"].forEach(function (eventName) {
      zone.addEventListener(eventName, function (event) {
        event.preventDefault();
        zone.classList.add("drag-over");
      });
    });
    ["dragleave", "drop"].forEach(function (eventName) {
      zone.addEventListener(eventName, function (event) {
        event.preventDefault();
        zone.classList.remove("drag-over");
      });
    });
    zone.addEventListener("drop", function (event) {
      var dropped = event.dataTransfer.files;
      if (!dropped || !dropped.length) return;
      if (input.multiple) {
        var transfer = new DataTransfer();
        Array.prototype.forEach.call(input.files, function (file) {
          transfer.items.add(file);
        });
        Array.prototype.forEach.call(dropped, function (file) {
          transfer.items.add(file);
        });
        input.files = transfer.files;
      } else {
        var single = new DataTransfer();
        single.items.add(dropped[0]);
        input.files = single.files;
      }
      renderList();
    });
  });
})();
