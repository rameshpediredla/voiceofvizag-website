/* Google Analytics 4 + CTA tracking for voiceofvizag.com */
(function () {
  var ID = 'G-RM7PV2BLXP';
  window.dataLayer = window.dataLayer || [];
  function gtag() { dataLayer.push(arguments); }
  window.gtag = gtag;
  gtag('js', new Date());
  gtag('config', ID);
  var s = document.createElement('script');
  s.async = true;
  s.src = 'https://www.googletagmanager.com/gtag/js?id=' + ID;
  document.head.appendChild(s);

  var HOST_LINKEDIN = 'ramesh-naidu-pediredla';

  function where(el) {
    var box = el.closest('dialog,header,footer,section,aside,main');
    if (!box) return 'page';
    return box.id || (typeof box.className === 'string' && box.className.split(' ')[0]) || box.tagName.toLowerCase();
  }
  function label(el) {
    return (el.innerText || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 100);
  }
  function platform(h) {
    if (/instagram\.com/.test(h)) return 'instagram';
    if (/linkedin\.com\/company/.test(h)) return 'linkedin';
    if (/(^|\/\/)(www\.)?x\.com|twitter\.com/.test(h)) return 'x';
    if (/facebook\.com/.test(h)) return 'facebook';
    if (/youtube\.com\/@/.test(h)) return 'youtube';
    return '';
  }
  function iframeVideoId() {
    var f = document.getElementById('yt');
    var m = f && f.src.match(/embed\/([\w-]{6,})/);
    return m ? m[1] : '';
  }

  document.addEventListener('click', function (e) {
    var el = e.target.closest('a,button');
    if (!el) return;
    var h = el.getAttribute('href') || '';
    var loc = where(el);
    var text = label(el);

    // Plays inside the site (homepage cards, Shorts, chapter jumps)
    if (el.dataset && el.dataset.play) {
      var isShort = !!el.closest('#shorts') || el.classList.contains('sthumb');
      gtag('event', 'play_video', {
        video_id: el.dataset.play,
        video_type: isShort ? 'short' : 'episode',
        start_seconds: +el.dataset.t || 0,
        play_trigger: el.dataset.t ? 'chapter' : 'card',
        cta_location: loc
      });
      return;
    }
    if (el.id === 'playLatest') {
      gtag('event', 'play_video', { video_id: 'latest', video_type: 'episode', play_trigger: 'hero', cta_location: loc });
      return;
    }
    // Chapter jumps on episode pages
    if (el.closest('.chapters') && el.dataset && el.dataset.t) {
      gtag('event', 'play_video', { video_id: iframeVideoId(), video_type: 'episode', start_seconds: +el.dataset.t, play_trigger: 'chapter', cta_location: loc });
      return;
    }
    if (!h) return;

    if (/sub_confirmation=1/.test(h)) {
      gtag('event', 'subscribe_click', { cta_location: loc, link_text: text });
    } else if (/youtube\.com\/(watch|shorts\/)|youtu\.be\//.test(h) || el.id === 'pYT') {
      gtag('event', 'watch_on_youtube', { link_url: h, video_type: /shorts\//.test(h) ? 'short' : 'episode', cta_location: loc });
    } else if (platform(h)) {
      gtag('event', 'social_click', { platform: platform(h), cta_location: loc });
    } else if (/linkedin\.com\/in\//.test(h)) {
      gtag('event', h.indexOf(HOST_LINKEDIN) > -1 ? 'host_link_click' : 'guest_linkedin_click', { link_url: h, destination: 'linkedin', cta_location: loc });
    } else if (/brownants\.com/.test(h)) {
      gtag('event', 'host_link_click', { link_url: h, destination: 'brownants', cta_location: loc });
    } else if (/\/episodes\//.test(h) || /^\.\.\/[\w-]+\/$/.test(h)) {
      gtag('event', 'open_episode_page', { link_url: h, link_text: text, cta_location: loc });
    }
  }, true);

  // Site search (homepage search box)
  var q = document.getElementById('q'), timer, last = '';
  if (q) {
    q.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        var term = q.value.trim().toLowerCase();
        if (term.length >= 2 && term !== last) {
          last = term;
          gtag('event', 'search', { search_term: term.slice(0, 100) });
        }
      }, 1500);
    });
  }
})();
