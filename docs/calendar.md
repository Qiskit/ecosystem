<!-- 1. FullCalendar v7 Stylesheets (Skeleton + Monarch Theme + Color Palette) -->
<link href="https://cdn.jsdelivr.net/npm/fullcalendar@7.1.5/skeleton.css" rel="stylesheet" />
<link href="https://cdn.jsdelivr.net/npm/fullcalendar@7.1.5/themes/monarch/theme.css" rel="stylesheet" />
<link href="https://cdn.jsdelivr.net/npm/fullcalendar@7.1.5/themes/monarch/palettes/purple.css" rel="stylesheet" />

<!-- 2. MkDocs Table CSS Reset -->
<style>
  #calendar table {
    display: table;
    margin: 0;
    border-collapse: collapse;
  }
  #calendar th,
  #calendar td {
    padding: 0;
    border: none;
  }
</style>

<!-- 3. Calendar Container -->
<div id="calendar"></div>

<!-- 4. Subscribe to the published feed -->
<p>
  <a class="md-button md-button--primary" href="https://calendar.google.com/calendar/r?cid=webcal%3A%2F%2Fqisk.it%2Frelease-ical">Google Calendar</a>
  <a class="md-button" href="https://outlook.live.com/calendar/0/addfromweb?url=https%3A%2F%2Fqisk.it%2Frelease-ical&amp;name=Qiskit%20releases">Outlook.com</a>
  <a class="md-button" href="https://outlook.office.com/calendar/0/addfromweb?url=https%3A%2F%2Fqisk.it%2Frelease-ical&amp;name=Qiskit%20releases">Outlook (work)</a>
  <a class="md-button" href="webcal://qisk.it/release-ical">Apple Calendar</a>
</p>
<p>
  Any other client: subscribe to <code>https://qisk.it/release-ical</code>. It is a live feed, so it
  follows the dates as they move, and calendar clients are asked to refresh it daily.
</p>

<!-- 5. Scripts (ical.js, FullCalendar Core, Theme Plugin, & iCalendar Plugin) -->
<script src="https://cdn.jsdelivr.net/npm/ical.js@1.5.0/build/ical.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/fullcalendar@7.1.5/all/global.js"></script>
<script src="https://cdn.jsdelivr.net/npm/fullcalendar@7.1.5/themes/monarch/global.js"></script>
<script src="https://cdn.jsdelivr.net/npm/@fullcalendar/icalendar@7.1.5/global.js"></script>

<!-- 6. Initialization -->
<script>
  document.addEventListener('DOMContentLoaded', function() {
    var calendarEl = document.getElementById('calendar');
    var calendar = new FullCalendar.Calendar(calendarEl, {
      initialView: 'agenda',
      views: {
        agenda: {
          type: 'list',
          duration: { months: 4 },
          dateAlignment: 'day', // from today, not from the 1st of this month
          dateIncrement: { months: 1 } // arrows page a month at a time
        }
      },
      headerToolbar: {
        left: 'prev,next today',
        center: 'title',
        right: 'agenda,dayGridMonth'
      },
      buttons: { agenda: { text: 'Agenda' } }, // v7 ignores buttonText for custom views
      height: 'auto', // no empty filler below the last event
      noEventsContent: 'No releases scheduled in the next 4 months',
      // FullCalendar wraps the whole row in the event URL, and a link inside a link is
      // invalid HTML, so drop it and render the body links from the feed instead.
      eventDataTransform: function(event) {
        event.url = null;
        return event;
      },
      eventContent: function(arg) {
        if (arg.view.type !== 'agenda') {
          return true; // leave the month grid chips as they are
        }
        var wrap = document.createElement('span');
        wrap.appendChild(document.createTextNode(arg.event.title));
        // One "Label: URL" per line, as build_calendar writes the body.
        (arg.event.extendedProps.description || '').split('\n').forEach(function(line) {
          var at = line.indexOf(': ');
          if (at < 0) { return; }
          var link = document.createElement('a');
          link.href = line.slice(at + 2);
          link.textContent = line.slice(0, at);
          link.setAttribute('aria-label', arg.event.title + ', ' + link.textContent);
          link.style.marginLeft = '1.2em';
          wrap.appendChild(link);
        });
        return { domNodes: [wrap] };
      },
      events: {
        // Not qisk.it/release-ical: its redirect carries no CORS header.
        url: 'https://qiskit.github.io/ecosystem/qiskit.ics',
        format: 'ics'
      }
    });
    calendar.render();
  });
</script>

