// Interviewer availability calendar (SP-004).
// The calendar runs in FullCalendar's "UTC" mode but shows the configured time zone's wall-clock
// times: the server sends and expects them without an offset, so a Date's UTC fields are the
// wall-clock fields. The server enforces every rule; the checks here only give early feedback.
(function () {
  "use strict";

  var element = document.getElementById("calendar");
  var dialog = document.getElementById("delete-dialog");
  var banner = document.getElementById("calendar-message");
  var url = element.dataset.url;
  var HOUR = 60 * 60 * 1000;

  // Wall-clock "now" as the server saw it, advanced by the browser's own clock.
  var offset = Date.parse(element.dataset.now + "Z") - Date.now();
  function now() {
    return new Date(Date.now() + offset);
  }

  function wallClock(date) {
    return date.toISOString().slice(0, 19);
  }

  function showError(message) {
    banner.textContent = message || element.dataset.error;
    banner.hidden = false;
  }

  function clearError() {
    banner.hidden = true;
  }

  // Sends a change to the server; resolves to true on success, otherwise shows the reason.
  function send(method, address, body) {
    var options = { method: method, headers: { Accept: "application/json" } };
    if (body) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(address, options)
      .then(function (response) {
        if (response.ok) {
          clearError();
          return true;
        }
        return response
          .json()
          .then(function (data) {
            showError(data.error);
          })
          .catch(function () {
            showError();
          })
          .then(function () {
            return false;
          });
      })
      .catch(function () {
        showError();
        return false;
      });
  }

  function sameDay(start, end) {
    return wallClock(start).slice(0, 10) === wallClock(new Date(end.getTime() - 1)).slice(0, 10);
  }

  function acceptable(start, end) {
    return end - start >= HOUR && sameDay(start, end) && start >= now();
  }

  var calendar = new FullCalendar.Calendar(element, {
    timeZone: "UTC",
    locale: element.dataset.locale,
    initialView: "fortnight",
    views: {
      fortnight: { type: "timeGrid", duration: { days: 7 }, dateIncrement: { days: 7 } },
    },
    initialDate: element.dataset.rangeStart,
    validRange: { start: element.dataset.rangeStart, end: element.dataset.rangeEnd },
    headerToolbar: { left: "prev,next", center: "title", right: "" },
    allDaySlot: false,
    slotDuration: "00:30:00",
    snapDuration: "00:30:00",
    slotMinTime: "00:00:00",
    slotMaxTime: "24:00:00",
    scrollTime: "07:00:00",
    height: 720,
    nowIndicator: true,
    now: now,
    slotLabelFormat: { hour: "numeric", minute: "2-digit", hour12: element.dataset.locale === "en" },
    eventTimeFormat: { hour: "numeric", minute: "2-digit", hour12: element.dataset.locale === "en" },
    selectable: true,
    selectMirror: true,
    selectOverlap: true,
    editable: true,
    eventOverlap: true,
    selectAllow: function (info) {
      return acceptable(info.start, info.end);
    },
    eventAllow: function (info) {
      return acceptable(info.start, info.end);
    },
    events: function (info, success, failure) {
      var query = "?start=" + encodeURIComponent(wallClock(info.start)) +
        "&end=" + encodeURIComponent(wallClock(info.end));
      fetch(url + query, { headers: { Accept: "application/json" } })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("failed");
          }
          return response.json();
        })
        .then(function (windows) {
          success(
            windows.map(function (w) {
              return {
                id: String(w.id),
                title: element.dataset.label,
                start: w.start,
                end: w.end,
                editable: !w.locked,
                classNames: w.locked ? ["locked"] : [],
              };
            })
          );
        })
        .catch(function (error) {
          showError();
          failure(error);
        });
    },
    select: function (info) {
      calendar.unselect();
      send("POST", url, { start: wallClock(info.start), end: wallClock(info.end) }).then(function () {
        calendar.refetchEvents();
      });
    },
    eventDrop: change,
    eventResize: change,
    eventClick: function (info) {
      if (info.event.classNames.indexOf("locked") !== -1) {
        return;
      }
      var formatter = new Intl.DateTimeFormat(element.dataset.locale, {
        timeZone: "UTC",
        dateStyle: "full",
        timeStyle: "short",
      });
      document.getElementById("delete-dialog-range").textContent =
        formatter.formatRange(info.event.start, info.event.end);
      dialog.returnValue = "";
      dialog.onclose = function () {
        if (dialog.returnValue !== "delete") {
          return;
        }
        send("DELETE", url + "/" + info.event.id).then(function () {
          calendar.refetchEvents();
        });
      };
      dialog.showModal();
    },
  });

  function change(info) {
    send("PUT", url + "/" + info.event.id, {
      start: wallClock(info.event.start),
      end: wallClock(info.event.end),
    }).then(function (ok) {
      if (!ok) {
        info.revert();
      }
      calendar.refetchEvents();
    });
  }

  calendar.render();
})();
