document.addEventListener("DOMContentLoaded",()=>{
  document.querySelectorAll(".flash-close").forEach(b=>b.addEventListener("click",()=>b.closest(".flash").remove()));
  const search=document.getElementById("tableSearch"), filter=document.getElementById("statusFilter");
  const apply=()=>{const q=(search?.value||"").toLowerCase(),s=filter?.value||"";
    document.querySelectorAll("#reportTable tbody tr[data-search]").forEach(row=>{
      row.hidden=!(row.dataset.search.includes(q)&&(!s||row.dataset.status===s));
    });
  };
  search?.addEventListener("input",apply);filter?.addEventListener("change",apply);
  document.querySelectorAll("form").forEach(form=>form.addEventListener("submit",e=>{
    if(form.dataset.confirm && !confirm(form.dataset.confirm)) e.preventDefault();
  }));
});
