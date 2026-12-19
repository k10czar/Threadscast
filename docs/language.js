// Every translation has a real URL. Keep the reader's section when switching languages.
const languages = document.querySelector('.languages');
languages.addEventListener('toggle', () => {
  if (!languages.open) return;
  for (const link of languages.querySelectorAll('a')) link.hash = location.hash;
});
document.addEventListener('click', event => {
  if (!languages.contains(event.target) || event.target.closest('a')) languages.open = false;
});
document.addEventListener('keydown', event => {
  if (languages.open && event.key === 'Escape') {
    languages.open = false;
    languages.querySelector('summary').focus();
  }
});
