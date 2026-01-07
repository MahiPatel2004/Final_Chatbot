document.addEventListener("DOMContentLoaded", () => {

  const addBtns = document.querySelectorAll('.addBtn');
  const adminkeyEl = document.getElementById('adminkey');
  const msg = document.getElementById('msg');
  const uploadPdfBtn = document.getElementById('uploadPdfBtn');
  const pdfFileInput = document.getElementById('pdfFile');

  function setMsg(text, ok=true){
    msg.textContent = text;
    msg.style.color = ok ? '#1b6d2c' : '#c62828';
  }

  async function sendEntry(section, text){
    const key = adminkeyEl.value.trim();
    if(!key) return setMsg('Admin key required', false);
    if(!text.trim()) return setMsg('Text required', false);

    try{
      const res = await fetch('/admin/add-entry', {
        method:'POST',
        headers:{
          'Content-Type':'application/json',
          'x-admin-key': key
        },
        body: JSON.stringify({ section, text })
      });

      const j = await res.json();
      if(res.ok) setMsg('Saved successfully');
      else setMsg(j.error || 'Save failed', false);

    }catch(err){
      console.error(err);
      setMsg('Server error', false);
    }
  }

  addBtns.forEach(btn=>{
    btn.addEventListener('click', ()=>{
      const section = btn.dataset.section;
      const text =
        section === 'self' ? selfText.value :
        section === 'society' ? societyText.value :
        natureText.value;

      sendEntry(section, text);
    });
  });

  uploadPdfBtn.addEventListener('click', async ()=>{
    const key = adminkeyEl.value.trim();
    if(!key) return setMsg('Admin key required', false);

    const file = pdfFileInput.files[0];
    if(!file) return setMsg('Select a PDF file', false);

    const fd = new FormData();
    fd.append('pdf', file);

    setMsg('Uploading PDF...');

    try{
      const res = await fetch('/admin/upload-pdf', {
        method:'POST',
        headers:{ 'x-admin-key': key },
        body: fd
      });

      const j = await res.json();
      if(res.ok) setMsg('PDF uploaded successfully');
      else setMsg(j.error || 'Upload failed', false);

    }catch(err){
      console.error(err);
      setMsg('PDF upload error', false);
    }
  });

});
