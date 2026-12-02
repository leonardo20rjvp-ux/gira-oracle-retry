"""Cria a VM Always Free 'gira-micro' (VM.Standard.E2.1.Micro) na Oracle Cloud.

- 1 OCPU AMD / 1 GB, Ubuntu 24.04 x86. O Always Free permite ate 2 dessas.
- So cria se nao existir outra 'gira-micro' ativa (nunca duplica).
- Mostra o IP publico no final.
"""
import os
import sys
import time

import oci


def saida(chave, valor):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.write(f"{chave}={valor}\n")

NOME = "gira-micro"
SHAPE = "VM.Standard.E2.1.Micro"
ATIVOS = {"PROVISIONING", "STARTING", "RUNNING", "STOPPING", "STOPPED"}


def ip_publico(config, compute, tenancy, inst_id):
    rede = oci.core.VirtualNetworkClient(config)
    for _ in range(30):
        anexos = compute.list_vnic_attachments(tenancy, instance_id=inst_id).data
        if anexos and anexos[0].vnic_id:
            vnic = rede.get_vnic(anexos[0].vnic_id).data
            if vnic.public_ip:
                return vnic.public_ip
        time.sleep(10)
    return None


def main():
    config = {
        "user": os.environ["OCI_USER"],
        "tenancy": os.environ["OCI_TENANCY"],
        "fingerprint": os.environ["OCI_FINGERPRINT"],
        "key_content": os.environ["OCI_KEY"],
        "region": os.environ.get("OCI_REGION", "sa-saopaulo-1"),
    }
    oci.config.validate_config(config)
    tenancy = config["tenancy"]
    compute = oci.core.ComputeClient(config)
    rede = oci.core.VirtualNetworkClient(config)
    iam = oci.identity.IdentityClient(config)

    existentes = [
        i for i in oci.pagination.list_call_get_all_results(
            compute.list_instances, compartment_id=tenancy).data
        if i.display_name == NOME and i.lifecycle_state in ATIVOS
    ]
    if existentes:
        inst = existentes[0]
        print(f"Ja existe: {inst.display_name} ({inst.lifecycle_state})")
        print(f"IP_PUBLICO={ip_publico(config, compute, tenancy, inst.id)}")
        saida("micro", "sim")
        return 0

    ad = iam.list_availability_domains(tenancy).data[0].name
    subnets = [s for s in rede.list_subnets(tenancy).data
               if s.lifecycle_state == "AVAILABLE" and not s.prohibit_public_ip_on_vnic]
    if not subnets:
        print("ERRO: nenhuma subnet publica encontrada.")
        return 1
    imagens = compute.list_images(
        tenancy, operating_system="Canonical Ubuntu", operating_system_version="24.04",
        shape=SHAPE, sort_by="TIMECREATED", sort_order="DESC").data
    imagens = [i for i in imagens if "Minimal" not in i.display_name] or imagens
    imagem = imagens[0]
    print(f"AD={ad} subnet={subnets[0].display_name} imagem={imagem.display_name}")

    detalhes = oci.core.models.LaunchInstanceDetails(
        compartment_id=tenancy, availability_domain=ad, display_name=NOME, shape=SHAPE,
        source_details=oci.core.models.InstanceSourceViaImageDetails(image_id=imagem.id),
        create_vnic_details=oci.core.models.CreateVnicDetails(
            subnet_id=subnets[0].id, assign_public_ip=True),
        metadata={"ssh_authorized_keys": os.environ["SSH_PUB"].strip()},
    )
    try:
        inst = compute.launch_instance(detalhes).data
    except oci.exceptions.ServiceError as e:
        print(f"Sem sucesso ({e.status} {e.code}): {e.message}")
        saida("micro", "nao")
        # Falta de vaga ou limite de requisicoes: esperado, tenta de novo no proximo ciclo.
        if e.status in (429, 500) or "capacity" in str(e.message).lower():
            return 0
        return 1
    print(f"CRIADA: {inst.display_name} {inst.id}")
    print(f"IP_PUBLICO={ip_publico(config, compute, tenancy, inst.id)}")
    saida("micro", "sim")
    return 0


if __name__ == "__main__":
    sys.exit(main())
