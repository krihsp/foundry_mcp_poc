import textwrap
from typing import List

def create_dl_script(admin_token: str, dl_name: str, dl_alias: str, dl_primary_smtp_address: str, dl_edison_domain_smtp1: str, dl_edison_domain_smtp2: str) -> str:
    ps_script = textwrap.dedent(f"""
            Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false

            # Create a new Distribution List
            New-DistributionGroup -Name "{dl_name}" -Alias "{dl_alias}" -PrimarySmtpAddress "{dl_primary_smtp_address}" -MemberDepartRestriction Closed -MemberJoinRestriction Closed

            Set-DistributionGroup -Identity "{dl_primary_smtp_address}" -EmailAddresses SMTP:"{dl_primary_smtp_address}",smtp:{dl_edison_domain_smtp1},smtp:{dl_edison_domain_smtp2}

            Set-DistributionGroup -Identity {dl_primary_smtp_address} -RequireSenderAuthenticationEnabled $false

            Disconnect-ExchangeOnline -Confirm:$true
        """).strip()    
    return ps_script


def add_owner_to_existing_dl_script(admin_token: str, dl_primary_email: str, owner_emails: List[str], role_assignment_policy: str) -> str:
    owners_ps_array = "@(" + ",".join([f'"{o.strip()}"' for o in owner_emails if o and o.strip()]) + ")"
 
    ps_script = textwrap.dedent(f"""
        $ErrorActionPreference = "Stop"
        
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false
 
        $dl_primary_email = "{dl_primary_email}"
        $NewOwners = {owners_ps_array}
        $RolePolicy = "{role_assignment_policy}"
 
        # Normalize: remove blanks + de-dup + lowercase
        $NewOwners = $NewOwners | Where-Object {{ $_ -and $_.Trim() -ne "" }} | ForEach-Object {{ $_.Trim().ToLower() }} | Select-Object -Unique
 
        $AddedOwners   = New-Object System.Collections.Generic.List[string]
        $SkippedOwners = New-Object System.Collections.Generic.List[string]
        $FailedOwners  = New-Object System.Collections.Generic.List[object]
 
        $PolicyApplied = New-Object System.Collections.Generic.List[string]
        $PolicyFailed  = New-Object System.Collections.Generic.List[object]
 
        try {{
            # --- Current owners (ManagedBy) ---
            $CurrentOwnerIds = @(Get-DistributionGroup -Identity $dl_primary_email | Select-Object -ExpandProperty ManagedBy)
 
            # Resolve current owners to SMTPs for "before" display
            $BeforeOwnerEmails = @()
            foreach ($oid in $CurrentOwnerIds) {{
                try {{
                    $smtp = (Get-Recipient -Identity $oid -ErrorAction Stop).PrimarySmtpAddress.ToString()
                    if ($smtp) {{ $BeforeOwnerEmails += $smtp }}
                }} catch {{
                    # ignore any non-resolvable edge cases
                }}
            }}
 
            # Create a hashset of existing owner IDs for fast lookup
            $ExistingOwnerIdSet = New-Object "System.Collections.Generic.HashSet[string]"
            foreach ($oid in $CurrentOwnerIds) {{
                [void]$ExistingOwnerIdSet.Add($oid.ToString())
            }}
 
            # We'll build updated owner IDs list starting from current
            $UpdatedOwnerIds = New-Object System.Collections.Generic.List[object]
            foreach ($oid in $CurrentOwnerIds) {{ $UpdatedOwnerIds.Add($oid) | Out-Null }}
 
            # --- Add new owners without removing existing ---
            foreach ($ownerEmail in $NewOwners) {{
                try {{
                    # Resolve email -> recipient identity (use Identity value to set ManagedBy cleanly)
                    $recip = Get-Recipient -Identity $ownerEmail -ErrorAction Stop
 
                    # Use recipient Identity (string) to compare/add
                    $recipId = $recip.Identity.ToString()
 
                    if ($ExistingOwnerIdSet.Contains($recipId)) {{
                        $SkippedOwners.Add($ownerEmail) | Out-Null
                        continue
                    }}
 
                    # Add to updated owners + set
                    $UpdatedOwnerIds.Add($recipId) | Out-Null
                    [void]$ExistingOwnerIdSet.Add($recipId)
 
                    $AddedOwners.Add($ownerEmail) | Out-Null
                }}
                catch {{
                    $FailedOwners.Add([ordered]@{{
                        owner = $ownerEmail
                        error = $_.Exception.Message
                    }}) | Out-Null
                }}
            }}
 
            # --- Update the DL owners (ManagedBy) ---
            # NOTE: -BypassSecurityGroupManagerCheck helps in some environments where you are not a current manager.
            Set-DistributionGroup -Identity $dl_primary_email -ManagedBy $UpdatedOwnerIds -BypassSecurityGroupManagerCheck -ErrorAction Stop
 
            # --- Apply Role Assignment Policy to NEWLY ADDED owners only ---
            foreach ($dl_owner in $AddedOwners) {{
                try {{
                    Set-Mailbox -Identity $dl_owner -RoleAssignmentPolicy $RolePolicy -ErrorAction Stop
                    $PolicyApplied.Add($dl_owner) | Out-Null
                }}
                catch {{
                    $PolicyFailed.Add([ordered]@{{
                        owner = $dl_owner
                        error = $_.Exception.Message
                    }}) | Out-Null
                }}
            }}
 
            # --- Owners after update (for verification) ---
            $AfterOwnerIds = @(Get-DistributionGroup -Identity $dl_primary_email | Select-Object -ExpandProperty ManagedBy)
 
            $AfterOwnerEmails = @()
            foreach ($oid in $AfterOwnerIds) {{
                try {{
                    $smtp = (Get-Recipient -Identity $oid -ErrorAction Stop).PrimarySmtpAddress.ToString()
                    if ($smtp) {{ $AfterOwnerEmails += $smtp }}
                }} catch {{
                    # ignore
                }}
            }}
 
            # Return JSON output
            $result = [ordered]@{{
                output  = @($AddedOwners)
                message = "Added the provided owners to the DL"
            }}
            $result | ConvertTo-Json -Compress
        }}
        catch {{
            $result = [ordered]@{{
                error = "Failed to add owners to DL"
                details = $_.Exception.Message
            }}
            $result | ConvertTo-Json -Compress
        }}
        finally {{
            Disconnect-ExchangeOnline -Confirm:$false
        }}
       """).strip()
 
    return ps_script


def remove_owner_from_existing_dl_script(admin_token: str, dl_primary_email: str, owner_emails: List[str]) -> str:
    ps_script = textwrap.dedent(f"""
        $remove_owners_email_ids_list = @({', '.join([f'"{email.strip()}"' for email in owner_emails if email and email.strip()])})
        $RemoveOwners = $remove_owners_email_ids_list
        
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false        

        # Get existing owners
        $CurrentOwners = Get-DistributionGroup -Identity "{dl_primary_email}" | Select-Object -ExpandProperty ManagedBy

        # Get email ID of all owners of DL before deletion
        $Owners = Get-DistributionGroup -Identity "{dl_primary_email}" | Select-Object -ExpandProperty ManagedBy
        $OwnersEmails = $Owners | ForEach-Object {{ Get-Mailbox -Identity $_ | Select-Object -ExpandProperty PrimarySmtpAddress }}
        Write-Host "The current owners of DL "{dl_primary_email}" before removal are: $OwnersEmails"

        # Filter out owners to be removed
        $UpdatedOwners = $OwnersEmails | Where-Object {{ $_ -notin $RemoveOwners }}
        # Write-Host "Updated owners after removal: $UpdatedOwners"

        # Update the distribution list owners
        Set-DistributionGroup -Identity "{dl_primary_email}" -ManagedBy $UpdatedOwners
        
        # Get email ID of all owners of DL after deletion
        $Owners = Get-DistributionGroup -Identity "{dl_primary_email}" | Select-Object -ExpandProperty ManagedBy
        $OwnersEmails = $Owners | ForEach-Object {{ Get-Mailbox -Identity $_ | Select-Object -ExpandProperty PrimarySmtpAddress }}
        Write-Host "The current owners of DL "{dl_primary_email}" after removal are: $OwnersEmails"

        Disconnect-ExchangeOnline -Confirm:$true
        """).strip()
    return ps_script


def add_member_to_existing_dl_script(admin_token: str, dl_primary_email: str, member_email: list[str]|str) -> str:
    ps_script1=""

    for member in member_email:
        ps_script1+=f"Add-DistributionGroupMember -Identity $DlPrimaryEmail -Member {member} -BypassSecurityGroupManagerCheck \n" 
   
    ps_script = textwrap.dedent(f"""        
        # Stop on errors
        $ErrorActionPreference = "Stop"

        # Variables
        $DlPrimaryEmail = "{dl_primary_email}"
        $MemberToAdd = "{member_email}"

        # Connect to Exchange Online
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false -ErrorAction Stop

        {ps_script1}

        Write-Output "ADDED: $MemberToAdd"

        # Disconnect
        Disconnect-ExchangeOnline -Confirm:$false

        """
    ).strip()

    return ps_script


def remove_member_from_existing_dl_script(admin_token: str, dl_primary_email: str, member_email: list[str]|str) -> str:
    ps_script1=""

    for member in member_email:
        ps_script1+=f"Remove-DistributionGroupMember -Identity $DlPrimaryEmail -Member {member} -Confirm:$false -BypassSecurityGroupManagerCheck \n" 
   
    ps_script = textwrap.dedent(f"""
        # Stop on errors
        $ErrorActionPreference = "Stop"

        # Variables
        $DlPrimaryEmail = "{dl_primary_email}"
        $MemberToRemove = "{member_email}"

        # Connect to Exchange Online
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false -ErrorAction Stop

        {ps_script1}
        Write-Output "REMOVED: $MemberToRemove"

        # Disconnect
        Disconnect-ExchangeOnline -Confirm:$false
        """
    ).strip()

    return ps_script


def get_owners_from_existing_dl_script(admin_token: str, dl_primary_email: str) -> str:
    ps_script = textwrap.dedent(f"""
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false

        # Get email ID of all owners of DL
        $Owners = Get-DistributionGroup -Identity "{dl_primary_email}" | Select-Object -ExpandProperty ManagedBy
        $OwnersEmails = $Owners | ForEach-Object {{ Get-Mailbox -Identity $_ | Select-Object -ExpandProperty PrimarySmtpAddress }}

        # Return JSON output
        $result = [ordered]@{{
            output  = @($OwnersEmails)
            message = "Retrieved the list of owners"
        }}
        $result | ConvertTo-Json -Compress

        Disconnect-ExchangeOnline -Confirm:$true
        """
    ).strip()
    return ps_script


def get_members_from_existing_dl_script(admin_token: str, dl_primary_email: str) -> str:
    ps_script = textwrap.dedent(f"""
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false
        
        # Get email ID of all members of DL
        $Members = Get-DistributionGroupMember -Identity "{dl_primary_email}" -ResultSize unlimited
        $MembersEmails = $Members | Select-Object -ExpandProperty PrimarySmtpAddress
        # $MembersEmails

        # Return JSON output
        $result = [ordered]@{{
            output  = @($MembersEmails)
            message = "Retrieved the list of members"
        }}
        $result | ConvertTo-Json -Compress

        Disconnect-ExchangeOnline -Confirm:$true
        """
    ).strip()
    return ps_script


def dl_name_change_script(admin_token: str, primary_email: str, new_dl_name: str) -> str:
    ps_script = textwrap.dedent(f"""
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false

        # Change the Distribution List name
        Set-DistributionGroup -Identity "{primary_email}" -DisplayName "{new_dl_name}"

        Write-Host "DL name changed to: {new_dl_name}"

        Disconnect-ExchangeOnline -Confirm:$true
        """
    ).strip()
    
    return ps_script


def dl_change_email_script(admin_token: str, old_dl_email: str, new_dl_email: str, new_dl_edison_domain_smtp1: str, new_dl_edison_domain_smtp2: str) -> str:
    ps_script = textwrap.dedent(f"""
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false

        Set-DistributionGroup -Identity "{old_dl_email}" `
            -EmailAddresses @(
                "SMTP:{new_dl_email}",
                "smtp:{new_dl_edison_domain_smtp1}",
                "smtp:{new_dl_edison_domain_smtp2}"
            )

        Write-Output "New addresses set: {new_dl_email}, {new_dl_edison_domain_smtp1}, {new_dl_edison_domain_smtp2}"
        Disconnect-ExchangeOnline -Confirm:$false
        """
    ).strip()
    return ps_script


def create_shared_mailbox_onprem_scripts(exchange_uri: str, exchange_username: str, exchange_password: str, mailbox_name: str) -> str:
    """
    Generate a PowerShell script that connects to Exchange on-prem via remote PowerShell and creates a shared remote mailbox.
    """

    on_premise_org_unit = "sce.eix.com/Office 365/Shared Mailboxes"
    mailbox_alias = mailbox_name.replace(" ", "")
    upn = f"{mailbox_alias}@sce.eix.com"
    remote_routing = f"{mailbox_alias}@edisonintl.mail.onmicrosoft.com"
    primary_smtp = f"{mailbox_alias}@sce.com"

    ps_script = textwrap.dedent(f"""
        $ErrorActionPreference = 'Stop'

        function Convert-PlainToSecureString {{
            param([Parameter(Mandatory=$true)][string]$Plain)
            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        $Uri = "{exchange_uri}"

        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        $Session = $null
        try {{
            $Session = New-PSSession -ConfigurationName Microsoft.Exchange `
                                     -ConnectionUri $Uri `
                                     -Credential $Cred `
                                     -Authentication Kerberos `
                                     -ErrorAction Stop

            Import-PSSession $Session -DisableNameChecking -AllowClobber | Out-Null

            New-RemoteMailbox `
                -UserPrincipalName '{upn}' `
                -Name '{mailbox_name}' `
                -DisplayName '{mailbox_name}' `
                -Alias '{mailbox_alias}' `
                -OnPremisesOrganizationalUnit '{on_premise_org_unit}' `
                -RemoteRoutingAddress '{remote_routing}' `
                -PrimarySmtpAddress '{primary_smtp}' `
                -AccountDisabled

            $result = [ordered]@{{
                output  = "{primary_smtp}"
                message = "Shared remote mailbox {primary_smtp} has been created successfully"
            }}
            $result | ConvertTo-Json -Compress
        }}
        catch {{
            $result = [ordered]@{{
                error   = "Failed to create shared remote mailbox"
                details = $_.Exception.Message
            }}
            $result | ConvertTo-Json -Compress
        }}
        finally {{
            if ($Session) {{ Remove-PSSession $Session -ErrorAction SilentlyContinue }}
        }}
    """).strip()

    return ps_script


def get_send_as_member_list_shared_mailbox_script(admin_token: str, shared_mailbox_email: str) -> str:
    ps_script = textwrap.dedent(f"""
        Import-Module ExchangeOnlineManagement -ErrorAction Stop
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false

        # === Helper: normalize identities ===
        function Normalize-Identity {{
            param($Identity)
            if ($Identity -is [string]) {{ return $Identity }}
            elseif ($Identity.PrimarySmtpAddress) {{ return $Identity.PrimarySmtpAddress.ToString() }}
            elseif ($Identity.DisplayName) {{ return $Identity.DisplayName }}
            elseif ($Identity.Name) {{ return $Identity.Name }}
            else {{ return ($Identity.ToString()) }}
        }}

        # === Collect shared mailbox ===
        $sharedMailboxes = Get-Mailbox -Identity "{shared_mailbox_email}" -ErrorAction SilentlyContinue

        $results = New-Object System.Collections.Generic.List[object]

        foreach ($mbx in $sharedMailboxes) {{
            $mbxIdentity = $mbx.PrimarySmtpAddress.ToString()

            # --- SEND AS ---
            # In Exchange Online, Send As is surfaced via Get-RecipientPermission
            $sendAsPerms = Get-RecipientPermission -Identity $mbxIdentity -ErrorAction SilentlyContinue |
                Where-Object {{
                    $_.AccessRights -contains "SendAs" -and
                    $_.Trustee -notmatch "NT AUTHORITY|S-1-5-"
                }}

            foreach ($perm in $sendAsPerms) {{
                $results.Add([pscustomobject]@{{
                    Mailbox         = $mbxIdentity
                    User            = Normalize-Identity $perm.Trustee
                    PermissionType  = "SendAs"
                    AccessRights    = ($perm.AccessRights -join ",")
                    IsInherited     = $false
                    Source          = "Get-RecipientPermission"
                }})
            }}
        }}

        $sorted = $results | Sort-Object User

        $result = [ordered]@{{
            output  = @($sorted)
            message = "Shared Mailbox List with 'Send As' permissions"
        }}
        $result | ConvertTo-Json -Compress

        Disconnect-ExchangeOnline -Confirm:$false
        """
    ).strip()
    return ps_script


def get_full_access_member_list_shared_mailbox_script(admin_token: str, shared_mailbox_email: str) -> str:
    ps_script = textwrap.dedent(f"""
        Import-Module ExchangeOnlineManagement -ErrorAction Stop
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false

        # === Helper: normalize identities ===
        function Normalize-Identity {{
            param($Identity)
            if ($Identity -is [string]) {{ return $Identity }}
            elseif ($Identity.PrimarySmtpAddress) {{ return $Identity.PrimarySmtpAddress.ToString() }}
            elseif ($Identity.DisplayName) {{ return $Identity.DisplayName }}
            elseif ($Identity.Name) {{ return $Identity.Name }}
            else {{ return ($Identity.ToString()) }}
        }}

        # === Collect shared mailbox ===
        $sharedMailboxes = Get-Mailbox -Identity "{shared_mailbox_email}" -ErrorAction SilentlyContinue

        $results = New-Object System.Collections.Generic.List[object]

        foreach ($mbx in $sharedMailboxes) {{
            $mbxIdentity = $mbx.PrimarySmtpAddress.ToString()

            # --- FULL ACCESS ---
            # Filter out inherited/system principals
            $fullAccessPerms = Get-MailboxPermission -Identity $mbxIdentity -ErrorAction SilentlyContinue |
                Where-Object {{
                    $_.AccessRights -contains "FullAccess" -and
                    -not $_.IsInherited -and
                    $_.User -notmatch "NT AUTHORITY|S-1-5-|Anonymous|Default|Exchange Servers|Discovery Management|Organization Management"
                }}

            foreach ($perm in $fullAccessPerms) {{
                $results.Add([pscustomobject]@{{
                    Mailbox         = $mbxIdentity
                    User            = Normalize-Identity $perm.User
                    PermissionType  = "FullAccess"
                    AccessRights    = ($perm.AccessRights -join ",")
                    IsInherited     = $perm.IsInherited
                    Source          = "Get-MailboxPermission"
                }})
            }}
        }}

        $sorted = $results | Sort-Object User

        $result = [ordered]@{{
            output  = @($sorted)
            message = "Shared Mailbox List with 'Full Access' permissions"
        }}
        $result | ConvertTo-Json -Compress

        Disconnect-ExchangeOnline -Confirm:$false
        """
    ).strip()
    return ps_script


def get_send_on_behalf_member_list_shared_mailbox_script(admin_token: str, shared_mailbox_email: str) -> str:
    ps_script = textwrap.dedent(f"""
        Import-Module ExchangeOnlineManagement -ErrorAction Stop
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false

        # === Helper: normalize identities ===
        function Normalize-Identity {{
            param($Identity)
            if ($Identity -is [string]) {{ return $Identity }}
            elseif ($Identity.PrimarySmtpAddress) {{ return $Identity.PrimarySmtpAddress.ToString() }}
            elseif ($Identity.DisplayName) {{ return $Identity.DisplayName }}
            elseif ($Identity.Name) {{ return $Identity.Name }}
            else {{ return ($Identity.ToString()) }}
        }}

        # === Collect shared mailbox ===
        $sharedMailboxes = Get-Mailbox -Identity "{shared_mailbox_email}" -ErrorAction SilentlyContinue

        $results = New-Object System.Collections.Generic.List[object]

        foreach ($mbx in $sharedMailboxes) {{
            $mbxIdentity = $mbx.PrimarySmtpAddress.ToString()

            # --- SEND ON BEHALF ---
            if ($mbx.GrantSendOnBehalfTo -and $mbx.GrantSendOnBehalfTo.Count -gt 0) {{
                foreach ($delegate in $mbx.GrantSendOnBehalfTo) {{
                    $results.Add([pscustomobject]@{{
                        Mailbox         = $mbxIdentity
                        User            = Normalize-Identity $delegate
                        PermissionType  = "SendOnBehalf"
                        AccessRights    = "SendOnBehalf"
                        IsInherited     = $false
                        Source          = "MailboxProperty(GrantSendOnBehalfTo)"
                    }})
                }}
            }}
        }}

        $sorted = $results | Sort-Object User

        $result = [ordered]@{{
            output  = @($sorted)
            message = "Shared Mailbox List with 'Send On Behalf' permissions"
        }}
        $result | ConvertTo-Json -Compress

        Disconnect-ExchangeOnline -Confirm:$false
        """
    ).strip()
    return ps_script


def add_member_send_as_access_script(admin_token: str, mailbox_identity: str, members_email: list[str]) -> str:
    members_array = "@(" + ",".join([f'"{m}"' for m in members_email]) + ")"
 
    ps_script = textwrap.dedent(f"""
        $token = "{admin_token}"
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken $token -ShowBanner:$false
       
        # Get existing SendAs trustees
        $existing = (Get-RecipientPermission -Identity "{mailbox_identity}" `
                        | Where-Object {{ $_.AccessRights -contains "SendAs" }} `
                        | Select-Object -ExpandProperty Trustee)
 
        # Members requested
        $members = {members_array}
        # Summary arrays
        $added = @()
        $skipped = @()
        $errors = @()
 
        foreach ($m in $members) {{
            try {{
                if ($existing -notcontains $m) {{
                    Add-RecipientPermission -Identity "{mailbox_identity}" -Trustee $m -AccessRights SendAs -Confirm:$false | Out-Null
                    $added += [pscustomobject]@{{
                        member = $m
                        action = "added"
                    }}
                }} else {{
                    $skipped += [pscustomobject]@{{
                        member = $m
                        action = "skipped"
                        reason = "already has SendAs"
                    }}
                }}
            }}
            catch {{
                $errors += [pscustomobject]@{{
                    member = $m
                    action = "error"
                    message = $_.Exception.Message
                }}
            }}
        }}
 
        Disconnect-ExchangeOnline -Confirm:$false
 
        # Final JSON summary
        $result = [pscustomobject]@{{
            mailbox = "{mailbox_identity}"
            added   = $added
            skipped = $skipped
            errors  = $errors
        }}
 
        $result | ConvertTo-Json -Depth 5
    """).strip()
 
    return ps_script


def add_member_send_on_behalf_access_script(
    admin_token: str,
    mailbox_identity: str,
    members_email: list[str],
    organization: str = "sce.com",
) -> str:
    """
    Generate a PowerShell script (as string) that:
      - Connects to Exchange Online using an Access Token
      - Retrieves existing SendOnBehalf delegates and resolves them to PrimarySmtpAddress
      - Normalizes requested members via Get-Recipient
      - Adds only those missing
      - Outputs per-member messages and a JSON summary
 
    PowerShell 5.1 compatible (no '??' operator).
    """
 
    members_array = "@(" + ",".join([f'"{m}"' for m in members_email]) + ")"
 
    ps_script = textwrap.dedent(f"""
        $ErrorActionPreference = "Stop"

        Connect-ExchangeOnline -Organization "{organization}" -AccessToken "{admin_token}" -ShowBanner:$false
 
        try {{
            # === 1. Get existing SendOnBehalf delegates for mailbox (resolve to SMTP) ===
            $mbx = Get-Mailbox -Identity "{mailbox_identity}" -ErrorAction Stop
 
            $existing = @()
 
            if ($mbx.GrantSendOnBehalfTo) {{
                # Expand property and resolve each to canonical SMTP
                $resolvedExisting = $mbx |
                    Select-Object -ExpandProperty GrantSendOnBehalfTo |
                    ForEach-Object {{
                        # Try to resolve using Get-Recipient with ResultSize Unlimited for consistency
                        $r = Get-Recipient -Identity $_ -ResultSize Unlimited -ErrorAction SilentlyContinue
                        if ($r -and $r.PrimarySmtpAddress) {{
                            $r.PrimarySmtpAddress.ToString().ToLower()
                        }} else {{
                            # Fallbacks if PrimarySmtpAddress is absent or resolution failed
                            $m = Get-Mailbox -Identity $_ -ErrorAction SilentlyContinue
                            if ($m -and $m.PrimarySmtpAddress) {{
                                $m.PrimarySmtpAddress.ToString().ToLower()
                            }} else {{
                                # Last resort: include raw string (may be DN/legacy)
                                $_.ToString().ToLower()
                            }}
                        }}
                    }} | Where-Object {{ $_ }}
 
                $existing = $resolvedExisting | Select-Object -Unique
            }}
 
            Write-Host "Existing SendOnBehalf delegates (normalized):" -ForegroundColor Cyan
            $existing | ForEach-Object {{ Write-Host " - $_" -ForegroundColor Cyan }}
 
            # === 2. Normalize requested members (trim, lowercase, resolve via Get-Recipient) ===
            $members = {members_array}
            $normalizedMembers = @()
 
            foreach ($m in $members) {{
                # PowerShell 5.1-safe null handling
                if ($null -eq $m) {{
                    $nm = ""
                }} else {{
                    $nm = $m.Trim().ToLower()
                }}
 
                if (-not [string]::IsNullOrWhiteSpace($nm)) {{
                    $rec = Get-Recipient -Identity $nm -ResultSize Unlimited -ErrorAction SilentlyContinue
                    if ($rec -and $rec.PrimarySmtpAddress) {{
                        $normalizedMembers += $rec.PrimarySmtpAddress.ToString().ToLower()
                    }} else {{
                        # Keep raw if not resolvable (still attempt add)
                        $normalizedMembers += $nm
                    }}
                }}
            }}
            $normalizedMembers = $normalizedMembers | Where-Object {{ $_ }} | Select-Object -Unique
 
            Write-Host "Requested members (normalized):" -ForegroundColor Cyan
            $normalizedMembers | ForEach-Object {{ Write-Host " - $_" -ForegroundColor Cyan }}
 
            # === 3. Prepare summary containers ===
            $added    = @()
            $skipped  = @()
            $errors   = @()
            $messages = @()
 
            # === 4. Add only missing delegates ===
            foreach ($nm in $normalizedMembers) {{
                try {{
                    if ($existing -notcontains $nm) {{
                        Set-Mailbox -Identity "{mailbox_identity}" -GrantSendOnBehalfTo @{{ Add = $nm }} | Out-Null
 
                        $added += [pscustomobject]@{{ member = $nm; action = "added" }}
                        $messages += "This email has been added: $nm"
                        Write-Host "This email has been added: $nm" -ForegroundColor Green
 
                        # Update our local existing set to reflect the change within this run
                        $existing += $nm
                        $existing = $existing | Select-Object -Unique
                    }} else {{
                        $skipped += [pscustomobject]@{{ member = $nm; action = "skipped"; reason = "already has SendOnBehalf" }}
                        $messages += "This email already exists: $nm"
                        Write-Host "This email already exists: $nm" -ForegroundColor Yellow
                    }}
                }} catch {{
                    $errors += [pscustomobject]@{{ member = $nm; action = "error"; message = $_.Exception.Message }}
                    $messages += "Error processing email: $nm — $($_.Exception.Message)"
                    Write-Host "Error processing email: $nm — $($_.Exception.Message)" -ForegroundColor Red
                }}
            }}
 
            # === 5. Build result and output JSON ===
            $result = [pscustomobject]@{{
                mailbox   = "{mailbox_identity}"
                added     = $added
                skipped   = $skipped
                errors    = $errors
                messages  = $messages
                timestamp = (Get-Date).ToString('s')
            }}
 
            $result | ConvertTo-Json -Depth 6
        }} catch {{
            Write-Error $_
            throw
        }} finally {{
            Disconnect-ExchangeOnline -Confirm:$false
        }}
    """).strip()
 
    return ps_script


def add_member_full_access_script(admin_token: str, mailbox_identity: str, members_email: list[str]) -> str:
    members_array = "@(" + ",".join([f'\"{m}\"' for m in members_email]) + ")"
 
    ps_script = textwrap.dedent(f"""
        $token = "{admin_token}"
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken $token -ShowBanner:$false
 
        # Get existing FullAccess trustees
        $existing = (Get-MailboxPermission -Identity "{mailbox_identity}" `
                        | Where-Object {{ $_.AccessRights -contains "FullAccess" -and $_.IsInherited -eq $false }} `
                        | Select-Object -ExpandProperty User)
 
        # Members requested
        $members = {members_array}
 
        # Summary arrays
        $added = @()
        $skipped = @()
        $errors = @()
 
        foreach ($m in $members) {{
            try {{
                if ($existing -notcontains $m) {{
                    Add-MailboxPermission -Identity "{mailbox_identity}" -User $m -AccessRights FullAccess -InheritanceType All -AutoMapping $true -Confirm:$false | Out-Null
                    $added += [pscustomobject]@{{
                        member = $m
                        action = "added"
                    }}
                }} else {{
                    $skipped += [pscustomobject]@{{
                        member = $m
                        action = "skipped"
                        reason = "already has FullAccess"
                    }}
                }}
            }}
            catch {{
                $errors += [pscustomobject]@{{
                    member = $m
                    action = "error"
                    message = $_.Exception.Message
                }}
            }}
        }}
 
        Disconnect-ExchangeOnline -Confirm:$false
 
        # Final JSON summary
        $result = [pscustomobject]@{{
            mailbox = "{mailbox_identity}"
            added   = $added
            skipped = $skipped
            errors  = $errors
        }}
 
        $result | ConvertTo-Json -Depth 5
    """).strip()
 
    return ps_script


def remove_send_as_members_shared_mailbox_script(admin_token: str, shared_mailbox_email: str, members_to_remove: List[str]) -> str:
    ps_script = textwrap.dedent(f"""
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken "{admin_token}" -ShowBanner:$false
 
        # === Helper: normalize identities ===
        function Normalize-Identity {{
            param($Identity)
            if ($Identity -is [string]) {{ return $Identity }}
            elseif ($Identity.PrimarySmtpAddress) {{ return $Identity.PrimarySmtpAddress.ToString() }}
            elseif ($Identity.DisplayName) {{ return $Identity.DisplayName }}
            elseif ($Identity.Name) {{ return $Identity.Name }}
            else {{ return ($Identity.ToString()) }}
        }}
 
        # === Config / Inputs ===
        $MailboxIdentity = "{shared_mailbox_email}"
        $MembersToRemove = @({",".join([f'"{m}"' for m in members_to_remove])})
 
        $results = New-Object System.Collections.Generic.List[object]
 
        # --- Existing Send-As principals ---
        $existing = Get-RecipientPermission -Identity $MailboxIdentity -ErrorAction SilentlyContinue |
                    Where-Object {{ $_.AccessRights -contains "SendAs" }}
 
        # Build lookup of current trustees (normalized, lower-cased)
        $existingTrustees = @{{}}
        foreach ($perm in $existing) {{
            $key = (Normalize-Identity $perm.Trustee)
            if ($key) {{
                $existingTrustees[$key.ToLower()] = $true
            }}
        }}
 
        foreach ($member in $MembersToRemove) {{
            $normalized = $member.ToLower()
            $hadPermission = $existingTrustees.ContainsKey($normalized)
 
            try {{
                if ($hadPermission) {{
                    Remove-RecipientPermission -Identity $MailboxIdentity -Trustee $member -AccessRights SendAs -Confirm:$false -ErrorAction Stop
                    $status = "Removed"
                }} else {{
                    # Attempt removal even if not detected (to cover display-name vs SMTP mismatches)
                    Remove-RecipientPermission -Identity $MailboxIdentity -Trustee $member -AccessRights SendAs -Confirm:$false -ErrorAction SilentlyContinue
                    $status = "NotPresent"
                }}
            }} catch {{
                $status = "Failed: " + $_.Exception.Message
            }}
 
            # Verify post-action
            $postCheck = Get-RecipientPermission -Identity $MailboxIdentity -ErrorAction SilentlyContinue |
                         Where-Object {{
                             $_.AccessRights -contains "SendAs" -and
                             (Normalize-Identity $_.Trustee).ToLower() -eq $normalized
                         }}
            $isRemoved = ($null -eq $postCheck)
 
            $results.Add([pscustomobject]@{{
                Mailbox        = $MailboxIdentity
                User           = $member
                PermissionType = "SendAs"
                Action         = "Remove"
                PreExisting    = [bool]$hadPermission
                Removed        = [bool]$isRemoved
                Status         = $status
                Source         = "Remove-RecipientPermission"
            }})
        }}
 
        $sorted = $results | Sort-Object User
 
        # Return JSON output (consistent across hosts)
        $result = [ordered]@{{
            output  = @($sorted)
            message = "Processed Send-As removals for shared mailbox."
        }}
        $result | ConvertTo-Json -Compress
 
        Disconnect-ExchangeOnline -Confirm:$true
        """
    ).strip()
    return ps_script


def remove_member_send_on_behalf_access_script(
    admin_token: str,
    mailbox_identity: str,
    members_email: list[str],
    organization: str = "sce.com",
) -> str:
    """
    Generate a PowerShell script (as string) that:
      - Connects to Exchange Online using an Access Token
      - Retrieves existing SendOnBehalf delegates (resolved to PrimarySmtpAddress)
      - Normalizes requested members
      - Removes only those that currently have SendOnBehalf
      - Outputs per-member messages and a JSON summary
    """
 
    members_array = "@(" + ",".join([f'"{m}"' for m in members_email]) + ")"
 
    ps_script = textwrap.dedent(f"""
        $ErrorActionPreference = "Stop"
 
        # === 0. Connect to Exchange Online ===
        Connect-ExchangeOnline -Organization "{organization}" -AccessToken "{admin_token}" -ShowBanner:$false
 
        try {{
            # === 1. Get existing SendOnBehalf delegates for mailbox (resolve to SMTP) ===
            $mbx = Get-Mailbox -Identity "{mailbox_identity}" -ErrorAction Stop
 
            $existing = @()
 
            if ($mbx.GrantSendOnBehalfTo) {{
                # Expand property and resolve each to canonical SMTP
                $resolvedExisting = $mbx |
                    Select-Object -ExpandProperty GrantSendOnBehalfTo |
                    ForEach-Object {{
                        # Try to resolve using Get-Recipient with ResultSize Unlimited for consistency
                        $r = Get-Recipient -Identity $_ -ResultSize Unlimited -ErrorAction SilentlyContinue
                        if ($r -and $r.PrimarySmtpAddress) {{
                            $r.PrimarySmtpAddress.ToString().ToLower()
                        }} else {{
                            # Fallbacks if PrimarySmtpAddress is absent or resolution failed
                            $m = Get-Mailbox -Identity $_ -ErrorAction SilentlyContinue
                            if ($m -and $m.PrimarySmtpAddress) {{
                                $m.PrimarySmtpAddress.ToString().ToLower()
                            }} else {{
                                # Last resort: include raw string (may be DN/legacy)
                                $_.ToString().ToLower()
                            }}
                        }}
                    }} | Where-Object {{ $_ }}
 
                $existing = $resolvedExisting | Select-Object -Unique
            }}
 
            Write-Host "Existing SendOnBehalf delegates (normalized):" -ForegroundColor Cyan
            $existing | ForEach-Object {{ Write-Host " - $_" -ForegroundColor Cyan }}
 
            # === 2. Normalize requested members (trim, lowercase, resolve via Get-Recipient) ===
            $members = {members_array}
            $normalizedMembers = @()
 
            foreach ($m in $members) {{
                # PowerShell 5.1-safe null handling
                if ($null -eq $m) {{
                    $nm = ""
                }} else {{
                    $nm = $m.Trim().ToLower()
                }}
 
                if (-not [string]::IsNullOrWhiteSpace($nm)) {{
                    $rec = Get-Recipient -Identity $nm -ResultSize Unlimited -ErrorAction SilentlyContinue
                    if ($rec -and $rec.PrimarySmtpAddress) {{
                        $normalizedMembers += $rec.PrimarySmtpAddress.ToString().ToLower()
                    }} else {{
                        # Keep raw if not resolvable (still attempt comparison)
                        $normalizedMembers += $nm
                    }}
                }}
            }}
            $normalizedMembers = $normalizedMembers | Where-Object {{ $_ }} | Select-Object -Unique
 
            Write-Host "Requested members for removal (normalized):" -ForegroundColor Cyan
            $normalizedMembers | ForEach-Object {{ Write-Host " - $_" -ForegroundColor Cyan }}
 
            # === 3. Prepare summary containers ===
            $removed  = @()
            $skipped  = @()
            $errors   = @()
            $messages = @()
 
            # === 4. Remove only existing delegates ===
            foreach ($nm in $normalizedMembers) {{
                try {{
                    if ($existing -contains $nm) {{
                        Set-Mailbox -Identity "{mailbox_identity}" -GrantSendOnBehalfTo @{{ Remove = $nm }} | Out-Null
 
                        $removed += [pscustomobject]@{{ member = $nm; action = "removed" }}
                        $messages += "This email has been removed: $nm"
                        Write-Host "This email has been removed: $nm" -ForegroundColor Green
 
                        # Update our local existing set to reflect the change within this run
                        $existing = $existing | Where-Object {{ $_ -ne $nm }} | Select-Object -Unique
                    }} else {{
                        $skipped += [pscustomobject]@{{ member = $nm; action = "skipped"; reason = "does not have SendOnBehalf" }}
                        $messages += "This email does not have SendOnBehalf: $nm"
                        Write-Host "This email does not have SendOnBehalf: $nm" -ForegroundColor Yellow
                    }}
                }} catch {{
                    $errors += [pscustomobject]@{{ member = $nm; action = "error"; message = $_.Exception.Message }}
                    $messages += "Error processing email: $nm — $($_.Exception.Message)"
                    Write-Host "Error processing email: $nm — $($_.Exception.Message)" -ForegroundColor Red
                }}
            }}
 
            # === 5. Build result and output JSON ===
            $result = [pscustomobject]@{{
                mailbox   = "{mailbox_identity}"
                removed   = $removed
                skipped   = $skipped
                errors    = $errors
                messages  = $messages
                timestamp = (Get-Date).ToString('s')
            }}
 
            $result | ConvertTo-Json -Depth 6
        }} catch {{
            Write-Error $_
            throw
        }} finally {{
            Disconnect-ExchangeOnline -Confirm:$false
        }}
    """).strip()
 
    return ps_script


def remove_member_full_access_script(admin_token: str, mailbox_identity: str, members_email: list[str]) -> str:
    members_array = "@(" + ",".join([f'\"{m}\"' for m in members_email]) + ")"
 
    ps_script = textwrap.dedent(f"""
        $token = "{admin_token}"
        Connect-ExchangeOnline -Organization "sce.com" -AccessToken $token -ShowBanner:$false
 
        # Get existing FullAccess trustees (non-inherited only)
        $existing = (Get-MailboxPermission -Identity "{mailbox_identity}" `
                        | Where-Object {{ $_.AccessRights -contains "FullAccess" -and $_.IsInherited -eq $false }} `
                        | Select-Object -ExpandProperty User)
 
        # Members requested for removal
        $members = {members_array}
 
        # Summary arrays
        $removed = @()
        $skipped = @()
        $errors = @()
 
        foreach ($m in $members) {{
            try {{
                if ($existing -contains $m) {{
                    Remove-MailboxPermission -Identity "{mailbox_identity}" -User $m -AccessRights FullAccess -Confirm:$false | Out-Null
                    $removed += [pscustomobject]@{{
                        member = $m
                        action = "removed"
                    }}
                }} else {{
                    $skipped += [pscustomobject]@{{
                        member = $m
                        action = "skipped"
                        reason = "does not have FullAccess"
                    }}
                }}
            }}
            catch {{
                $errors += [pscustomobject]@{{
                    member = $m
                    action = "error"
                    message = $_.Exception.Message
                }}
            }}
        }}
 
        Disconnect-ExchangeOnline -Confirm:$false
 
        # Final JSON summary
        $result = [pscustomobject]@{{
            mailbox = "{mailbox_identity}"
            removed = $removed
            skipped = $skipped
            errors  = $errors
        }}
 
        $result | ConvertTo-Json -Depth 5
    """).strip()
 
    return ps_script


def update_name_shared_mailbox_onprem_scripts(exchange_uri: str, exchange_username: str, exchange_password: str, new_mailbox_name: str, primary_smtp: str) -> str:
    """
    Generate a PowerShell script that connects to Exchange on-prem via remote PowerShell and creates a shared remote mailbox.
    """

    mailbox_alias = new_mailbox_name.replace(" ", "")
    upn = f"{mailbox_alias}@sce.eix.com"

    ps_script = textwrap.dedent(f"""
        $ErrorActionPreference = 'Stop'

        function Convert-PlainToSecureString {{
            param([Parameter(Mandatory=$true)][string]$Plain)
            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}
                                
        $Uri = "{exchange_uri}"

        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        $Session = $null
        try {{
            $Session = New-PSSession -ConfigurationName Microsoft.Exchange `
                                     -ConnectionUri $Uri `
                                     -Credential $Cred `
                                     -Authentication Kerberos `
                                     -ErrorAction Stop

            Import-PSSession $Session -DisableNameChecking -AllowClobber | Out-Null

            Set-RemoteMailbox `
                -Identity '{primary_smtp}' `
                -Name '{new_mailbox_name}' `
                -DisplayName '{new_mailbox_name}' `
                -Alias '{mailbox_alias}' `
                -UserPrincipalName '{upn}' `
                -ErrorAction Stop

            $result = [ordered]@{{
                output  = "{primary_smtp}"
                message = "Shared mailbox name updated successfully to {new_mailbox_name}"
            }}
            $result | ConvertTo-Json -Compress
        }}
        catch {{
            $result = [ordered]@{{
                error   = "Failed to update shared mailbox name for {primary_smtp}"
                details = $_.Exception.Message
            }}
            $result | ConvertTo-Json -Compress
        }}
        finally {{
            if ($Session) {{ Remove-PSSession $Session -ErrorAction SilentlyContinue }}
        }}
    """).strip()

    return ps_script


def update_email_address_shared_mailbox_onprem_scripts(exchange_uri: str, exchange_username: str, exchange_password: str, new_primary_smtp: str, existing_primary_smtp: str) -> str:
    """
    Generate a PowerShell script that connects to Exchange on-prem via remote PowerShell and creates a shared remote mailbox.
    """

    mailbox_alias = new_primary_smtp.split("@")[0]
    new_primary_smtp = new_primary_smtp
    remote_routing = f"{mailbox_alias}@edisonintl.mail.onmicrosoft.com"

    ps_script = textwrap.dedent(f"""
        $ErrorActionPreference = 'Stop'

        function Convert-PlainToSecureString {{
            param([Parameter(Mandatory=$true)][string]$Plain)
            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}
                                
        $Uri = "{exchange_uri}"

        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        $Session = $null
        try {{
            $Session = New-PSSession -ConfigurationName Microsoft.Exchange `
                                     -ConnectionUri $Uri `
                                     -Credential $Cred `
                                     -Authentication Kerberos `
                                     -ErrorAction Stop

            Import-PSSession $Session -DisableNameChecking -AllowClobber | Out-Null

            Set-RemoteMailbox `
                -Identity '{existing_primary_smtp}' `
                -PrimarySmtpAddress '{new_primary_smtp}' `
                -RemoteRoutingAddress '{remote_routing}' `
                -ErrorAction Stop

            $result = [ordered]@{{
                output  = "{new_primary_smtp}"
                message = "Primary SMTP for {existing_primary_smtp} has been updated successfully to {new_primary_smtp}"
            }}
            $result | ConvertTo-Json -Compress
        }}
        catch {{
            $result = [ordered]@{{
                error   = "Failed to update primary SMTP for {existing_primary_smtp}"
                details = $_.Exception.Message
            }}
            $result | ConvertTo-Json -Compress
        }}
        finally {{
            if ($Session) {{ Remove-PSSession $Session -ErrorAction SilentlyContinue }}
        }}
    """).strip()

    return ps_script